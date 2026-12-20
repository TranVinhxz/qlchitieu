import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  CheckOutlined,
  CloseOutlined,
  DeleteOutlined,
  DatabaseOutlined,
  PlusOutlined,
  RobotOutlined,
  SendOutlined,
  WarningOutlined,
} from "@ant-design/icons";
import {
  Alert,
  App,
  Avatar,
  Button,
  Card,
  Col,
  Empty,
  Input,
  List,
  Popconfirm,
  Row,
  Select,
  Space,
  Spin,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import { PageHeader } from "@/layouts/MainLayout";
import { useAuth } from "@/context/AuthContext";
import { aiApi, userApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { formatDateTime, PERSONA_LABELS } from "@/utils/format";
import type { AIAction, AiStatus, ChatMessage, Conversation, Persona } from "@/types";

const PERSONA_COLORS: Record<string, string> = { gentle: "green", direct: "blue", strict: "volcano" };

const ACTION_TYPE_LABELS: Record<string, string> = {
  create_transaction: "Tạo giao dịch",
  create_transfer: "Chuyển ví",
  create_budget: "Tạo ngân sách",
  create_goal: "Tạo mục tiêu tiết kiệm",
  create_meal_plan: "Lập thực đơn",
};

export default function ChatbotPage() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { settings, refreshSettings } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [status, setStatus] = useState<AiStatus | null>(null);
  const [reindexing, setReindexing] = useState(false);
  const [loadingConv, setLoadingConv] = useState(false);
  const [pendingAction, setPendingAction] = useState<AIAction | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const autoSentRef = useRef(false);

  const persona: Persona = settings?.ai_persona || "gentle";

  const loadConversations = async () => {
    try {
      const { data } = await aiApi.conversations();
      setConversations(data);
    } catch {
      // bỏ qua
    }
  };

  useEffect(() => {
    void loadConversations();
    aiApi.status().then((r) => setStatus(r.data)).catch(() => undefined);
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  // Câu hỏi truyền từ Dashboard (?q=...)
  useEffect(() => {
    const q = searchParams.get("q");
    if (q && !autoSentRef.current) {
      autoSentRef.current = true;
      setSearchParams({}, { replace: true });
      void sendText(q);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  const selectConversation = async (id: string) => {
    setActiveId(id);
    setLoadingConv(true);
    setPendingAction(null);
    try {
      const { data } = await aiApi.getConversation(id);
      setMessages(data.messages);
    } catch {
      // bỏ qua
    } finally {
      setLoadingConv(false);
    }
  };

  const newConversation = async () => {
    try {
      const { data } = await aiApi.createConversation();
      setActiveId(data.id);
      setMessages([]);
      setPendingAction(null);
      await loadConversations();
    } catch (e) {
      message.error(errorMessage(e, "Không tạo được cuộc trò chuyện"));
    }
  };

  const deleteConversation = async (id: string) => {
    try {
      await aiApi.deleteConversation(id);
      if (activeId === id) {
        setActiveId(null);
        setMessages([]);
        setPendingAction(null);
      }
      await loadConversations();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được cuộc trò chuyện"));
    }
  };

  const changePersona = async (value: Persona) => {
    try {
      await userApi.updateSettings({ ai_persona: value });
      await refreshSettings();
      message.success(`Đã chuyển phong cách tư vấn: ${PERSONA_LABELS[value]}`);
    } catch (e) {
      message.error(errorMessage(e, "Không đổi được phong cách"));
    }
  };

  const sendText = async (rawText: string) => {
    const text = rawText.trim();
    if (!text || sending) return;
    setInput("");
    const optimistic: ChatMessage = {
      id: `local-${Date.now()}`,
      role: "user",
      content: text,
      sources: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimistic]);
    setSending(true);
    try {
      const { data } = await aiApi.chat(text, activeId);
      setActiveId(data.conversation_id);
      setMessages((prev) => [...prev, data.message]);
      setPendingAction(data.action && (data.action.status === "pending" || data.action.status === "awaiting_info") ? data.action : null);
      if (data.fallback) {
        message.warning("Ollama không phản hồi — đã trả lời bằng số liệu backend.");
      }
      await loadConversations();
    } catch (e) {
      message.error(errorMessage(e, "Không gửi được tin nhắn"));
      setMessages((prev) => prev.filter((m) => m.id !== optimistic.id));
      setInput(text);
    } finally {
      setSending(false);
    }
  };

  const send = () => void sendText(input);

  const confirmAction = async () => {
    if (!pendingAction) return;
    setActionBusy(true);
    try {
      const { data } = await aiApi.confirmAction(pendingAction.id);
      message.success("Đã thực hiện thao tác");
      setPendingAction(null);
      // Tải lại hội thoại để hiển thị kết quả thật từ backend
      if (activeId) {
        const { data: conv } = await aiApi.getConversation(activeId);
        setMessages(conv.messages);
      }
    } catch (e) {
      message.error(errorMessage(e, "Không thực hiện được thao tác"));
    } finally {
      setActionBusy(false);
    }
  };

  const cancelAction = async () => {
    if (!pendingAction) return;
    setActionBusy(true);
    try {
      await aiApi.cancelAction(pendingAction.id);
      message.info("Đã hủy thao tác");
      setPendingAction(null);
    } catch (e) {
      message.error(errorMessage(e, "Không hủy được thao tác"));
    } finally {
      setActionBusy(false);
    }
  };

  const reindex = async () => {
    setReindexing(true);
    try {
      const { data } = await aiApi.reindex();
      message.success(`Đã lập chỉ mục ${data.indexed} tài liệu (${data.backend === "qdrant" ? "Qdrant" : "cục bộ"})`);
      const { data: st } = await aiApi.status();
      setStatus(st);
    } catch (e) {
      message.error(errorMessage(e, "Không xây dựng được chỉ mục RAG. Kiểm tra Ollama/Qdrant."));
    } finally {
      setReindexing(false);
    }
  };

  const statusBanner = useMemo(() => {
    if (!status) return null;
    const ollama = status.ollama;
    if (!ollama.available) {
      return (
        <Alert
          type="error"
          showIcon
          message="Ollama chưa chạy"
          description="Chatbot sẽ trả lời bằng số liệu backend (không có phân tích AI). Hãy chạy `ollama serve` và `ollama pull qwen3:4b`."
          style={{ marginBottom: 12 }}
        />
      );
    }
    if (!ollama.model_available) {
      return (
        <Alert
          type="warning"
          showIcon
          message={`Model ${ollama.model} chưa có trong Ollama`}
          description={`Hãy chạy: ollama pull ${ollama.model}. Trong lúc chờ, chatbot dùng câu trả lời fallback.`}
          style={{ marginBottom: 12 }}
        />
      );
    }
    return null;
  }, [status]);

  const qdrantLabel = status?.rag.qdrant_available
    ? "Qdrant đang chạy"
    : status?.rag.local_vectors
      ? `Fallback cục bộ (${status.rag.local_vectors} vector)`
      : "Chưa có chỉ mục RAG";

  return (
    <div>
      <PageHeader
        title="AI Chatbot cố vấn tài chính"
        subtitle="Hỏi về tình hình chi tiêu của bạn — AI dùng dữ liệu thật từ database"
        extra={
          <Space wrap>
            <Tooltip title="Phong cách tư vấn (lưu trong cài đặt)">
              <Select
                value={persona}
                onChange={changePersona}
                style={{ width: 160 }}
                options={[
                  { value: "gentle", label: "🌿 Nhẹ nhàng" },
                  { value: "direct", label: "🎯 Thẳng thắn" },
                  { value: "strict", label: "🔥 Nghiêm khắc" },
                ]}
              />
            </Tooltip>
            <Tooltip title="Xây dựng lại chỉ mục RAG từ món ăn, thực phẩm và kiến thức">
              <Button icon={<DatabaseOutlined />} loading={reindexing} onClick={reindex}>
                Lập chỉ mục RAG
              </Button>
            </Tooltip>
            <Button type="primary" icon={<PlusOutlined />} onClick={newConversation}>
              Cuộc trò chuyện mới
            </Button>
          </Space>
        }
      />

      {statusBanner}

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={7}>
          <Card title="Lịch sử hội thoại" bodyStyle={{ padding: 8 }}>
            {conversations.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="Chưa có cuộc trò chuyện" />
            ) : (
              <List
                size="small"
                dataSource={conversations}
                renderItem={(c) => (
                  <List.Item
                    onClick={() => void selectConversation(c.id)}
                    style={{
                      cursor: "pointer",
                      borderRadius: 8,
                      padding: "8px 10px",
                      background: activeId === c.id ? "rgba(99,102,241,0.1)" : undefined,
                    }}
                    actions={[
                      <Popconfirm
                        key="del"
                        title="Xóa cuộc trò chuyện này?"
                        onConfirm={(e) => {
                          e?.stopPropagation();
                          void deleteConversation(c.id);
                        }}
                        okText="Xóa"
                        cancelText="Hủy"
                      >
                        <Button
                          type="text"
                          size="small"
                          danger
                          icon={<DeleteOutlined />}
                          onClick={(e) => e.stopPropagation()}
                          aria-label="Xóa cuộc trò chuyện"
                        />
                      </Popconfirm>,
                    ]}
                  >
                    <List.Item.Meta
                      avatar={<Avatar icon={<RobotOutlined />} style={{ background: "#6366f1" }} />}
                      title={<Typography.Text ellipsis style={{ maxWidth: 170 }}>{c.title}</Typography.Text>}
                      description={<span style={{ fontSize: 11 }}>{formatDateTime(c.updated_at)}</span>}
                    />
                  </List.Item>
                )}
              />
            )}
          </Card>

          <Card size="small" style={{ marginTop: 12 }} title="Trạng thái dịch vụ">
            <Space direction="vertical" size={6} style={{ width: "100%" }}>
              <Space wrap>
                <Tag color={status?.ollama.available ? "green" : "red"}>
                  Ollama: {status?.ollama.available ? "đang chạy" : "không phản hồi"}
                </Tag>
                <Tag color={status?.ollama.model_available ? "green" : "orange"}>
                  Model: {status?.ollama.model || "qwen3:4b"}
                </Tag>
              </Space>
              <Space wrap>
                <Tag color={status?.rag.qdrant_available ? "green" : "default"}>{qdrantLabel}</Tag>
              </Space>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                Phong cách hiện tại: <b>{PERSONA_LABELS[persona]}</b>. Đổi phong cách ở đây hoặc trong Cài đặt tài khoản.
              </Typography.Text>
              <Button size="small" type="link" style={{ padding: 0 }} onClick={() => navigate("/settings")}>
                Đi tới cài đặt chi tiết
              </Button>
            </Space>
          </Card>
        </Col>

        <Col xs={24} lg={17}>
          <Card
            bodyStyle={{ padding: 0 }}
            title={
              <Space>
                <Avatar icon={<RobotOutlined />} style={{ background: "linear-gradient(135deg,#6366f1,#22d3ee)" }} />
                <span>Cố vấn tài chính SmartSpend</span>
                <Tag color={PERSONA_COLORS[persona]}>{PERSONA_LABELS[persona]}</Tag>
              </Space>
            }
          >
            <div
              style={{
                height: "58vh",
                minHeight: 380,
                overflowY: "auto",
                padding: 16,
                display: "flex",
                flexDirection: "column",
                gap: 14,
                background: "rgba(148,163,184,0.04)",
              }}
            >
              {loadingConv ? (
                <div style={{ textAlign: "center", padding: 40 }}><Spin /></div>
              ) : messages.length === 0 ? (
                <div style={{ margin: "auto", textAlign: "center", maxWidth: 520 }}>
                  <RobotOutlined style={{ fontSize: 42, color: "#6366f1", marginBottom: 12 }} />
                  <Typography.Title level={5}>Xin chào! Tôi có thể giúp gì cho tài chính của bạn?</Typography.Title>
                  <Typography.Paragraph type="secondary">
                    Tôi trả lời dựa trên dữ liệu thật (ví, giao dịch, ngân sách, mục tiêu). Khi bạn yêu cầu thêm giao dịch, chuyển ví hay tạo ngân sách, tôi sẽ hiển thị bản xem trước và chỉ thực hiện sau khi bạn xác nhận.
                  </Typography.Paragraph>
                  <Space wrap style={{ justifyContent: "center" }}>
                    {[
                      "Tháng này tôi chi tiêu thế nào?",
                      "Số dư các ví của tôi?",
                      "Ngân sách ăn uống còn lại bao nhiêu?",
                      "Thêm giao dịch ăn sáng 30k tiền mặt hôm nay",
                      "Chuyển tiền từ Tiền mặt sang Tài khoản ngân hàng 200k",
                    ].map((q) => (
                      <Button key={q} size="small" onClick={() => { setInput(q); }}>
                        {q}
                      </Button>
                    ))}
                  </Space>
                </div>
              ) : (
                messages.map((m) => {
                  const isUser = m.role === "user";
                  return (
                    <div
                      key={m.id}
                      style={{
                        display: "flex",
                        justifyContent: isUser ? "flex-end" : "flex-start",
                        gap: 8,
                      }}
                    >
                      {!isUser && <Avatar icon={<RobotOutlined />} style={{ background: "#6366f1", flexShrink: 0 }} />}
                      <div style={{ maxWidth: "78%" }}>
                        <div
                          style={{
                            padding: "10px 14px",
                            borderRadius: 14,
                            whiteSpace: "pre-wrap",
                            lineHeight: 1.6,
                            background: isUser ? "#6366f1" : "var(--ant-color-bg-container, #fff)",
                            color: isUser ? "#fff" : undefined,
                            boxShadow: "0 1px 3px rgba(15,23,42,0.08)",
                            border: isUser ? "none" : "1px solid rgba(148,163,184,0.22)",
                          }}
                        >
                          {m.content}
                        </div>
                        {!isUser && m.sources && m.sources.length > 0 && (
                          <div style={{ marginTop: 4, fontSize: 11 }}>
                            <Typography.Text type="secondary">Nguồn RAG: </Typography.Text>
                            {m.sources.slice(0, 4).map((s, i) => (
                              <Tag key={i} style={{ fontSize: 10 }}>
                                {s.kind === "recipe" ? "Món ăn" : s.kind === "product" ? "Thực phẩm" : "Kiến thức"}
                                {s.name ? `: ${s.name}` : ""}
                              </Tag>
                            ))}
                          </div>
                        )}
                      </div>
                      {isUser && <Avatar style={{ background: "#0ea5e9", flexShrink: 0 }}>Tôi</Avatar>}
                    </div>
                  );
                })
              )}
              {sending && (
                <div style={{ display: "flex", gap: 8 }}>
                  <Avatar icon={<RobotOutlined />} style={{ background: "#6366f1" }} />
                  <div style={{ padding: "10px 14px", borderRadius: 14, background: "rgba(148,163,184,0.12)" }}>
                    <Spin size="small" /> <Typography.Text type="secondary">AI đang phân tích dữ liệu tài chính của bạn... (model local có thể mất 1-2 phút)</Typography.Text>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>

            {pendingAction && (
              <div
                style={{
                  padding: "10px 14px",
                  borderTop: "1px solid rgba(148,163,184,0.2)",
                  background:
                    pendingAction.status === "pending"
                      ? "rgba(99,102,241,0.07)"
                      : "rgba(245,158,11,0.09)",
                }}
              >
                <Space wrap style={{ width: "100%", justifyContent: "space-between" }}>
                  <Space wrap>
                    <Tag color="blue">{ACTION_TYPE_LABELS[pendingAction.action_type] || pendingAction.action_type}</Tag>
                    {pendingAction.status === "pending" ? (
                      <Typography.Text strong>Chờ bạn xác nhận — chưa có dữ liệu nào được ghi</Typography.Text>
                    ) : (
                      <Typography.Text strong>Đang chờ bổ sung thông tin</Typography.Text>
                    )}
                  </Space>
                  <Space wrap>
                    {pendingAction.status === "pending" && (
                      <Button type="primary" icon={<CheckOutlined />} loading={actionBusy} onClick={confirmAction}>
                        Xác nhận thực hiện
                      </Button>
                    )}
                    <Button icon={<CloseOutlined />} loading={actionBusy} onClick={cancelAction}>
                      Hủy
                    </Button>
                  </Space>
                </Space>
                {pendingAction.status === "pending" && (
                  <pre
                    style={{
                      margin: "8px 0 0",
                      whiteSpace: "pre-wrap",
                      fontFamily: "inherit",
                      fontSize: 13,
                      lineHeight: 1.6,
                    }}
                  >
                    {pendingAction.preview}
                  </pre>
                )}
                {pendingAction.status === "awaiting_info" && pendingAction.question && (
                  <Typography.Paragraph style={{ margin: "8px 0 0" }}>{pendingAction.question}</Typography.Paragraph>
                )}
              </div>
            )}

            <div style={{ padding: 12, borderTop: "1px solid rgba(148,163,184,0.2)", display: "flex", gap: 8 }}>
              <Input.TextArea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onPressEnter={(e) => {
                  if (!e.shiftKey) {
                    e.preventDefault();
                    void send();
                  }
                }}
                placeholder={
                  pendingAction?.status === "awaiting_info"
                    ? "Nhập thông tin còn thiếu (VD: 50k, danh mục Ăn uống)..."
                    : "Nhập câu hỏi hoặc yêu cầu... (Enter để gửi, Shift+Enter xuống dòng)"
                }
                autoSize={{ minRows: 1, maxRows: 4 }}
                maxLength={4000}
                disabled={sending}
              />
              <Button type="primary" icon={<SendOutlined />} onClick={send} loading={sending} disabled={!input.trim()}>
                Gửi
              </Button>
            </div>
          </Card>
          <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 8 }}>
            <WarningOutlined /> Trợ lý AI chỉ tư vấn dựa trên dữ liệu thực tế và không tự thực hiện giao dịch: mọi thao tác ghi đều phải qua bản xem trước và được bạn xác nhận. Nếu Ollama ngừng hoạt động, chatbot sẽ trả lời bằng bảng số liệu do backend tính.
          </Typography.Paragraph>
        </Col>
      </Row>
    </div>
  );
}
