from __future__ import annotations

import json
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.finance_context import build_finance_context
from app.ai.ollama_client import OllamaUnavailable, extract_json, ollama
from app.ai.prompts import PERSONAS, build_system_prompt, persona_label
from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.chatbot import AIAction, ChatbotConversation, ChatbotMessage
from app.models.user import User, UserSettings
from app.rag import service as rag
from app.schemas.common import Message
from app.schemas.more import ChatMessageIn, ChatMessageOut, ChatReplyOut, ConversationOut

router = APIRouter(prefix="/ai", tags=["AI Chatbot & RAG"])


def _persona_for(db: Session, user: User) -> str:
    s = db.execute(select(UserSettings).where(UserSettings.user_id == user.id)).scalars().first()
    return s.ai_persona if s and s.ai_persona in PERSONAS else "gentle"


def _conv_to_out(conv: ChatbotConversation) -> ConversationOut:
    msgs = []
    for m in conv.messages:
        try:
            sources = json.loads(m.sources or "[]")
        except ValueError:
            sources = []
        msgs.append(
            ChatMessageOut(id=m.id, role=m.role, content=m.content, sources=sources, created_at=m.created_at)
        )
    return ConversationOut(
        id=conv.id, title=conv.title, created_at=conv.created_at, updated_at=conv.updated_at, messages=msgs
    )


def _own_conv(db: Session, user: User, conv_id: str) -> ChatbotConversation:
    conv = db.execute(
        select(ChatbotConversation)
        .options(selectinload(ChatbotConversation.messages))
        .where(ChatbotConversation.id == conv_id)
    ).scalars().first()
    if conv is None or conv.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cuộc trò chuyện không tồn tại")
    return conv


def _fallback_answer(db: Session, user: User) -> str:
    """Trả lời bằng số liệu backend khi Ollama không hoạt động (không bịa số)."""
    from app.services.finance import dashboard_summary, month_key

    mk = month_key(date.today())
    s = dashboard_summary(db, user, mk)
    lines = [
        "⚠️ Ollama hiện không phản hồi, nên tôi chưa thể phân tích bằng AI. "
        "Dưới đây là số liệu thực tế do hệ thống tính:",
        f"- Tháng {mk}: thu {s['total_income']:,.0f} đ, chi {s['total_expense']:,.0f} đ, "
        f"số dư {s['balance']:,.0f} đ (tỷ lệ tiết kiệm {s['savings_rate']:.1f}%).",
    ]
    if s["by_category"]:
        top = s["by_category"][0]
        lines.append(f"- Danh mục chi nhiều nhất: {top['name']} ({top['amount']:,.0f} đ, {top['percent']:.0f}%).")
    if s["budgets"]:
        for b in s["budgets"][:3]:
            lines.append(f"- Ngân sách {b['category_name']}: còn {b['remaining']:,.0f}/{b['amount']:,.0f} đ.")
    lines.append("Bạn có thể kiểm tra Ollama bằng lệnh `ollama list` và đảm bảo model đã chạy.")
    return "\n".join(lines)


@router.get("/status", summary="Trạng thái Ollama, Qdrant, RAG")
async def ai_status():
    health = await ollama.health()
    return {
        "ollama": health,
        "rag": rag.rag_status(),
        "personas": [{"id": k, "label": v["label"], "description": v["description"]} for k, v in PERSONAS.items()],
    }


@router.get("/personas", summary="Danh sách phong cách tư vấn AI")
def list_personas():
    return [{"id": k, "label": v["label"], "description": v["description"]} for k, v in PERSONAS.items()]


@router.get("/conversations", response_model=list[ConversationOut], summary="Danh sách cuộc trò chuyện")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convs = (
        db.execute(
            select(ChatbotConversation)
            .options(selectinload(ChatbotConversation.messages))
            .where(ChatbotConversation.user_id == user.id)
            .order_by(ChatbotConversation.updated_at.desc())
            .limit(50)
        )
        .scalars()
        .unique()
        .all()
    )
    return [_conv_to_out(c) for c in convs]


@router.post(
    "/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED, summary="Tạo cuộc trò chuyện mới"
)
def create_conversation(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = ChatbotConversation(user_id=user.id, title="Cuộc trò chuyện mới")
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationOut(id=conv.id, title=conv.title, created_at=conv.created_at, updated_at=conv.updated_at, messages=[])


@router.get("/conversations/{conv_id}", response_model=ConversationOut, summary="Chi tiết cuộc trò chuyện")
def get_conversation(conv_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _conv_to_out(_own_conv(db, user, conv_id))


@router.delete("/conversations/{conv_id}", response_model=Message, summary="Xóa cuộc trò chuyện")
def delete_conversation(conv_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _own_conv(db, user, conv_id)
    db.delete(conv)
    db.commit()
    return Message(message="Đã xóa cuộc trò chuyện")


@router.post("/chat", response_model=ChatReplyOut, summary="Gửi tin nhắn cho Trợ lý AI (truy vấn hoặc đề xuất thao tác)")
async def chat(payload: ChatMessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.conversation_id:
        conv = _own_conv(db, user, payload.conversation_id)
    else:
        conv = ChatbotConversation(user_id=user.id, title=payload.message.strip()[:80] or "Cuộc trò chuyện mới")
        db.add(conv)
        db.flush()

    user_msg = ChatbotMessage(conversation_id=conv.id, role="user", content=payload.message)
    db.add(user_msg)
    if conv.title == "Cuộc trò chuyện mới":
        conv.title = payload.message.strip()[:80]
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    # 0) Trợ lý AI: nhận diện ý định + trích xuất trường + hỏi lại + xem trước hành động ghi
    from app.ai import assistant

    # Nếu đang có hành động chờ bổ sung thông tin → gộp văn bản để trích xuất lại
    pending_awaiting = (
        db.execute(
            select(AIAction)
            .where(AIAction.conversation_id == conv.id, AIAction.status == "awaiting_info")
            .order_by(AIAction.created_at.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
    intent = assistant.detect_intent(payload.message)
    if intent == "chat" and pending_awaiting is not None:
        # Người dùng đang trả lời câu hỏi làm rõ → giữ ý định của hành động trước
        intent = pending_awaiting.action_type.replace("create_", "create_")
        action_type = pending_awaiting.action_type
    elif intent.startswith("create_"):
        action_type = intent
    else:
        action_type = ""

    if action_type:
        extractors = {
            "create_transaction": assistant.extract_create_transaction,
            "create_transfer": assistant.extract_create_transfer,
            "create_budget": assistant.extract_create_budget,
            "create_goal": assistant.extract_create_goal,
            "create_meal_plan": assistant.extract_create_meal_plan,
        }
        extractor = extractors[action_type]
        source_text = payload.message
        if pending_awaiting is not None:
            try:
                prev = json.loads(pending_awaiting.payload_json or "{}")
            except ValueError:
                prev = {}
            source_text = (prev.get("_source_text") or "") + " " + payload.message
        extracted = extractor(db, user, source_text)
        extracted["_source_text"] = source_text
        missing = extracted.pop("missing", [])

        def _ask(question: str, action: AIAction | None = None) -> ChatReplyOut:
            msg = ChatbotMessage(conversation_id=conv.id, role="assistant", content=question)
            db.add(msg)
            conv.updated_at = datetime.now(timezone.utc)
            if action is None:
                action = AIAction(
                    user_id=user.id,
                    conversation_id=conv.id,
                    action_type=action_type,
                    payload_json=json.dumps(extracted, ensure_ascii=False),
                    preview="",
                    status="awaiting_info",
                    question=question,
                )
                db.add(action)
            else:
                action.payload_json = json.dumps(extracted, ensure_ascii=False)
                action.question = question
                action.status = "awaiting_info"
            db.commit()
            db.refresh(msg)
            db.refresh(action)
            return ChatReplyOut(
                conversation_id=conv.id,
                message=ChatMessageOut(id=msg.id, role="assistant", content=msg.content, sources=[], created_at=msg.created_at),
                persona=persona_label(_persona_for(db, user)),
                ai_available=False,
                fallback=False,
                intent=action_type,
                action=assistant.action_to_dict(action),
            )

        # Hỏi lại khi thiếu thông tin bắt buộc
        if missing:
            questions = {
                "amount": "số tiền",
                "category": "danh mục (ví dụ: Ăn uống, Di chuyển, Mua sắm...)",
                "source_wallet": "ví nguồn",
                "destination_wallet": "ví nhận",
                "name": "tên mục tiêu",
            }
            ask_parts = [questions[m] for m in missing if m in questions]
            question = "Để thực hiện, tôi cần thêm thông tin: " + ", ".join(ask_parts) + ". Bạn bổ sung giúp tôi nhé?"
            if pending_awaiting is not None:
                return _ask(question, pending_awaiting)
            return _ask(question)

        # Xác thực bằng backend
        errors, preview = assistant.validate_action(db, user, action_type, extracted)
        if errors:
            question = "Thông tin chưa hợp lệ: " + " ".join(errors) + " Bạn kiểm tra và nhập lại nhé?"
            if pending_awaiting is not None:
                return _ask(question, pending_awaiting)
            return _ask(question)

        # Xem trước hành động — CHỜ XÁC NHẬN, chưa ghi dữ liệu
        action = pending_awaiting if pending_awaiting is not None else AIAction(
            user_id=user.id, conversation_id=conv.id, action_type=action_type, payload_json="{}"
        )
        action.action_type = action_type
        action.payload_json = json.dumps(extracted, ensure_ascii=False)
        action.preview = preview
        action.status = "pending"
        action.question = ""
        if pending_awaiting is None:
            db.add(action)
        preview_text = (
            "Tôi sẽ thực hiện thao tác sau — vui lòng kiểm tra và bấm **Xác nhận** để thực hiện, "
            "hoặc **Hủy** nếu chưa đúng:\n\n" + preview
        )
        msg = ChatbotMessage(conversation_id=conv.id, role="assistant", content=preview_text)
        db.add(msg)
        conv.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(msg)
        db.refresh(action)
        return ChatReplyOut(
            conversation_id=conv.id,
            message=ChatMessageOut(id=msg.id, role="assistant", content=msg.content, sources=[], created_at=msg.created_at),
            persona=persona_label(_persona_for(db, user)),
            ai_available=False,
            fallback=False,
            intent=action_type,
            action=assistant.action_to_dict(action),
        )

    # 1) Ngữ cảnh tài chính thực tế do backend tính
    finance_ctx = build_finance_context(db, user)

    # 2) RAG (Qdrant hoặc fallback local)
    docs, rag_backend = await rag.retrieve(payload.message, limit=4)
    knowledge = rag.knowledge_text(docs)

    # 3) Lịch sử hội thoại (tối đa 10 tin gần nhất) + prompt theo phong cách
    persona = _persona_for(db, user)
    history = (
        db.execute(
            select(ChatbotMessage)
            .where(ChatbotMessage.conversation_id == conv.id)
            .order_by(ChatbotMessage.created_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    history = list(reversed(history))
    messages = [{"role": "system", "content": build_system_prompt(persona, finance_ctx, knowledge)}]
    for m in history:
        if m.role in ("user", "assistant"):
            messages.append({"role": m.role, "content": m.content})

    ai_available = True
    fallback = False
    try:
        # Qwen3:4B chạy local dễ "lẫn" phần suy luận vào câu trả lời nếu để văn bản tự do.
        # Ràng buộc JSON {"answer": "..."} giúp phản hồi ngắn, đúng tiếng Việt và nhanh hơn nhiều.
        raw = await ollama.chat(messages, temperature=0.4, num_predict=500, format_json=True)
        answer = ""
        try:
            parsed = extract_json(raw)
            if isinstance(parsed, dict):
                answer = str(parsed.get("answer") or parsed.get("response") or parsed.get("content") or "").strip()
            elif isinstance(parsed, str):
                answer = parsed.strip()
        except ValueError:
            answer = raw.strip()
        if not answer:
            raise OllamaUnavailable("Ollama trả về nội dung rỗng")
    except OllamaUnavailable:
        ai_available = False
        fallback = True
        answer = _fallback_answer(db, user)

    sources = [
        {"kind": d.get("kind"), "name": d.get("name"), "recipe_id": d.get("recipe_id"), "score": round(float(d.get("score", 0)), 3)}
        for d in docs
    ]
    if rag_backend not in ("qdrant", "local"):
        sources = []
    assistant_msg = ChatbotMessage(
        conversation_id=conv.id,
        role="assistant",
        content=answer,
        sources=json.dumps(sources, ensure_ascii=False),
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant_msg)
    # Thông tin ví/ngân sách ăn uống cho AI (có thể cập nhật ngay sau thao tác ghi)
    return ChatReplyOut(
        conversation_id=conv.id,
        message=ChatMessageOut(
            id=assistant_msg.id,
            role="assistant",
            content=assistant_msg.content,
            sources=sources,
            created_at=assistant_msg.created_at,
        ),
        persona=persona_label(persona),
        ai_available=ai_available,
        fallback=fallback,
        intent=intent,
    )


def _own_action(db: Session, user: User, action_id: str) -> AIAction:
    from app.models.chatbot import AIAction

    action = db.get(AIAction, action_id)
    if action is None or action.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hành động không tồn tại")
    return action


@router.post("/actions/{action_id}/confirm", summary="Xác nhận và thực thi hành động AI (thao tác ghi)")
def confirm_action(action_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.ai import assistant
    from app.models.chatbot import AIAction

    action = _own_action(db, user, action_id)
    if action.status == "confirmed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Hành động này đã được xác nhận trước đó")
    if action.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Chỉ xác nhận được hành động đang chờ xác nhận",
        )
    payload = json.loads(action.payload_json or "{}")
    errors, preview = assistant.validate_action(db, user, action.action_type, payload)
    if errors:
        action.status = "failed"
        action.result_json = json.dumps({"errors": errors}, ensure_ascii=False)
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=" ".join(errors))
    try:
        result = assistant.execute_action(db, user, action)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        action = _own_action(db, user, action_id)
        action.status = "failed"
        action.result_json = json.dumps({"error": str(exc)[:300]}, ensure_ascii=False)
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Không thực hiện được: {str(exc)[:200]}") from exc
    action.status = "confirmed"
    action.result_json = json.dumps(result, ensure_ascii=False, default=str)
    # Ghi kết quả thật vào hội thoại
    summary = "Đã thực hiện xong:\n" + preview + "\n\nKết quả từ hệ thống: " + json.dumps(result, ensure_ascii=False, default=str)
    msg = ChatbotMessage(conversation_id=action.conversation_id, role="assistant", content=summary)
    db.add(msg)
    db.commit()
    db.refresh(action)
    return assistant.action_to_dict(action)


@router.post("/actions/{action_id}/cancel", summary="Hủy hành động AI đang chờ xác nhận")
def cancel_action(action_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.ai import assistant

    action = _own_action(db, user, action_id)
    if action.status not in ("pending", "awaiting_info"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Không thể hủy hành động này")
    action.status = "cancelled"
    db.commit()
    db.refresh(action)
    return assistant.action_to_dict(action)


@router.post("/rag/reindex", summary="Xây dựng lại chỉ mục RAG (embedding món ăn, thực phẩm, kiến thức)")
async def rag_reindex(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Chỉ mục dùng chung cho toàn bộ dữ liệu món ăn/thực phẩm (không phải dữ liệu riêng tư của người dùng)
    result = await rag.reindex(db)
    if result.get("indexed", 0) == 0:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=result.get("message", "Không thể xây dựng chỉ mục"))
    return result


@router.post("/rag/search", summary="Tìm kiếm kiến thức RAG")
async def rag_search(
    query: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=5, ge=1, le=20),
    user: User = Depends(get_current_user),
):
    docs, backend = await rag.retrieve(query, limit)
    return {"backend": backend, "results": docs}
