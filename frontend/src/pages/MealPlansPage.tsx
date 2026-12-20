import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  CalendarOutlined,
  DeleteOutlined,
  PlusOutlined,
  ShoppingCartOutlined,
  ThunderboltOutlined,
  WarningOutlined,
} from "@ant-design/icons";
import {
  Alert,
  App,
  Button,
  Card,
  Col,
  DatePicker,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Progress,
  Row,
  Select,
  Space,
  Spin,
  Switch,
  Tag,
  Typography,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { PageHeader } from "@/layouts/MainLayout";
import { useAuth } from "@/context/AuthContext";
import { budgetApi, mealApi, recipeApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { useApi } from "@/hooks/useApi";
import { addDaysISO, formatDate, formatVND, MEAL_LABELS, todayISO } from "@/utils/format";
import type { FoodBudgetState, MealPlan, MealPlanItem, Recipe } from "@/types";

const MEAL_ORDER: Record<string, number> = { breakfast: 0, lunch: 1, dinner: 2, snack: 3 };

export default function MealPlansPage() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const { settings } = useAuth();
  const { data: plans, loading, reload } = useApi<MealPlan[]>(() => mealApi.list().then((r) => r.data));
  const { data: foodBudget, reload: reloadFoodBudget } = useApi<FoodBudgetState>(
    () => budgetApi.foodBudget().then((r) => r.data)
  );
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [generateOpen, setGenerateOpen] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [detail, setDetail] = useState<MealPlan | null>(null);
  const [swapItem, setSwapItem] = useState<MealPlanItem | null>(null);
  const [swapRecipeId, setSwapRecipeId] = useState<string | undefined>(undefined);
  const [swapping, setSwapping] = useState(false);
  const [form] = Form.useForm();

  useEffect(() => {
    recipeApi.list().then((r) => setRecipes(r.data)).catch(() => undefined);
  }, []);

  const openGenerate = () => {
    form.resetFields();
    form.setFieldsValue({
      start_date: dayjs(),
      days: 7,
      people_count: settings?.people_count || 1,
      daily_budget: null,
      use_food_budget: true,
      available_ingredients: [],
      preferred_foods: settings?.preferred_foods || [],
      disliked_foods: settings?.disliked_foods || [],
      max_cook_minutes: settings?.max_cook_minutes || 30,
      goal: settings?.dietary_goal || "",
      meal_types: ["breakfast", "lunch", "dinner"],
      use_ai: false,
    });
    setGenerateOpen(true);
  };

  const submitGenerate = async () => {
    try {
      const values = await form.validateFields();
      setGenerating(true);
      const { data } = await mealApi.generate({
        start_date: (values.start_date as Dayjs).format("YYYY-MM-DD"),
        days: values.days,
        people_count: values.people_count,
        daily_budget: values.daily_budget ?? null,
        total_budget: null,
        use_food_budget: values.use_food_budget !== false,
        available_ingredients: values.available_ingredients || [],
        preferred_foods: values.preferred_foods || [],
        disliked_foods: values.disliked_foods || [],
        max_cook_minutes: values.max_cook_minutes,
        goal: values.goal || "",
        title: values.title || "",
        use_ai: !!values.use_ai,
        meal_types: values.meal_types,
      });
      setGenerateOpen(false);
      setDetail(data);
      await reloadFoodBudget();
      const warnings = data.budget_warnings || [];
      if (warnings.length > 0) {
        message.warning(warnings[0]);
      } else {
        message.success("Đã tạo thực đơn");
      }
      await reload();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không tạo được thực đơn"));
    } finally {
      setGenerating(false);
    }
  };

  const openDetail = async (id: string) => {
    try {
      const { data } = await mealApi.get(id);
      setDetail(data);
    } catch (e) {
      message.error(errorMessage(e, "Không tải được thực đơn"));
    }
  };

  const makeShopping = async (plan: MealPlan) => {
    try {
      const { data } = await mealApi.makeShoppingList(plan.id);
      message.success(`Đã tạo danh sách đi chợ (${data.items.length} nguyên liệu)`);
      navigate("/shopping-lists");
    } catch (e) {
      message.error(errorMessage(e, "Không tạo được danh sách đi chợ"));
    }
  };

  const removePlan = async (id: string) => {
    try {
      await mealApi.remove(id);
      if (detail?.id === id) setDetail(null);
      message.success("Đã xóa thực đơn");
      await reload();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được thực đơn"));
    }
  };

  const submitSwap = async () => {
    if (!detail || !swapItem || !swapRecipeId) return;
    setSwapping(true);
    try {
      const { data } = await mealApi.swapItem(detail.id, swapItem.id, { recipe_id: swapRecipeId });
      setDetail(data);
      setSwapItem(null);
      message.success("Đã đổi món");
      await reload();
    } catch (e) {
      message.error(errorMessage(e, "Không đổi được món"));
    } finally {
      setSwapping(false);
    }
  };

  const grouped = useMemo(() => {
    if (!detail) return [];
    const map = new Map<string, MealPlanItem[]>();
    for (const it of detail.items) {
      const arr = map.get(it.day_date) || [];
      arr.push(it);
      map.set(it.day_date, arr);
    }
    return Array.from(map.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, items]) => ({ date, items: [...items].sort((a, b) => MEAL_ORDER[a.meal_type] - MEAL_ORDER[b.meal_type]) }));
  }, [detail]);

  const swapCandidates = useMemo(() => {
    if (!swapItem) return [];
    return recipes.filter((r) => r.meal_type === swapItem.meal_type || swapItem.meal_type === "snack");
  }, [recipes, swapItem]);

  return (
    <div>
      <PageHeader
        title="Kế hoạch bữa ăn"
        subtitle="Lập thực đơn theo ngân sách Ăn uống còn lại, ưu tiên nguyên liệu sẵn có và sở thích của bạn"
        extra={
          <Button type="primary" icon={<ThunderboltOutlined />} onClick={openGenerate}>
            Tạo thực đơn mới
          </Button>
        }
      />

      <Card
        size="small"
        style={{ marginBottom: 16 }}
        title="Ngân sách Ăn uống tháng này (nguồn duy nhất cho thực đơn)"
        extra={<Button type="link" onClick={() => navigate("/wallets")}>Quản lý ngân sách</Button>}
      >
        {foodBudget ? (
          foodBudget.has_budget ? (
            <Row gutter={[12, 12]}>
              <Col xs={12} md={6}>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>Hạn mức</Typography.Text>
                <div><Typography.Text strong>{formatVND(foodBudget.amount)}</Typography.Text></div>
              </Col>
              <Col xs={12} md={6}>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>Đã chi</Typography.Text>
                <div><Typography.Text strong style={{ color: "#ef4444" }}>{formatVND(foodBudget.spent)}</Typography.Text></div>
              </Col>
              <Col xs={12} md={6}>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>Còn lại</Typography.Text>
                <div>
                  <Typography.Text strong style={{ color: foodBudget.remaining < 0 ? "#ef4444" : "#10b981" }}>
                    {formatVND(foodBudget.remaining)}
                  </Typography.Text>
                </div>
              </Col>
              <Col xs={12} md={6}>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>Còn {foodBudget.days_left} ngày → trung bình</Typography.Text>
                <div><Typography.Text strong style={{ color: "#6366f1" }}>{formatVND(foodBudget.remaining_per_day)}/ngày</Typography.Text></div>
              </Col>
            </Row>
          ) : (
            <Space wrap>
              <Typography.Text type="secondary">
                Chưa thiết lập ngân sách cho danh mục Ăn uống tháng này. Thực đơn sẽ không bị giới hạn ngân sách cho đến khi bạn đặt hạn mức.
              </Typography.Text>
              <Button size="small" type="primary" onClick={() => navigate("/wallets")}>Thiết lập ngân sách</Button>
            </Space>
          )
        ) : (
          <Spin size="small" />
        )}
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={detail ? 9 : 24}>
          <Card title="Thực đơn đã tạo" loading={loading}>
            {(plans || []).length === 0 ? (
              <Empty description="Chưa có thực đơn nào">
                <Button type="primary" onClick={openGenerate}>Tạo thực đơn đầu tiên</Button>
              </Empty>
            ) : (
              <Space direction="vertical" style={{ width: "100%" }} size={10}>
                {(plans || []).map((p) => (
                  <Card
                    key={p.id}
                    size="small"
                    hoverable
                    onClick={() => void openDetail(p.id)}
                    style={{ borderColor: detail?.id === p.id ? "#6366f1" : undefined }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                      <div>
                        <Typography.Text strong>{p.title}</Typography.Text>
                        <div style={{ fontSize: 12 }}>
                          <Typography.Text type="secondary">
                            {formatDate(p.start_date)} · {p.days} ngày · {p.people_count} người
                          </Typography.Text>
                        </div>
                      </div>
                      <Space size={2} onClick={(e) => e.stopPropagation()}>
                        <Popconfirm title="Xóa thực đơn này?" onConfirm={() => removePlan(p.id)} okText="Xóa" cancelText="Hủy">
                          <Button type="text" size="small" danger icon={<DeleteOutlined />} aria-label="Xóa" />
                        </Popconfirm>
                      </Space>
                    </div>
                    <div style={{ marginTop: 8, display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                      <Tag color={p.within_budget ? "green" : "red"}>
                        {formatVND(p.estimated_cost)}
                        {p.budget ? ` / ${formatVND(p.budget)}` : ""}
                      </Tag>
                      {p.budget !== null && (
                        <Tag color={p.within_budget ? "blue" : "orange"}>
                          {p.within_budget ? "Trong ngân sách" : "Vượt ngân sách"}
                        </Tag>
                      )}
                    </div>
                  </Card>
                ))}
              </Space>
            )}
          </Card>
        </Col>

        {detail && (
          <Col xs={24} lg={15}>
            <Card
              title={
                <Space wrap>
                  <CalendarOutlined />
                  <span>{detail.title}</span>
                </Space>
              }
              extra={
                <Space wrap>
                  <Button icon={<ShoppingCartOutlined />} onClick={() => void makeShopping(detail)}>
                    Tạo danh sách đi chợ
                  </Button>
                </Space>
              }
            >
              <Row gutter={[12, 12]} style={{ marginBottom: 14 }}>
                <Col xs={12} sm={6}>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>Chi phí ước tính</Typography.Text>
                  <div><Typography.Text strong>{formatVND(detail.estimated_cost)}</Typography.Text></div>
                </Col>
                <Col xs={12} sm={6}>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>Ngân sách</Typography.Text>
                  <div><Typography.Text strong>{detail.budget !== null ? formatVND(detail.budget) : "Không giới hạn"}</Typography.Text></div>
                </Col>
                <Col xs={12} sm={6}>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>Còn lại</Typography.Text>
                  <div>
                    <Typography.Text strong type={detail.budget_remaining !== null && detail.budget_remaining < 0 ? "danger" : undefined}>
                      {detail.budget_remaining !== null ? formatVND(detail.budget_remaining) : "—"}
                    </Typography.Text>
                  </div>
                </Col>
                <Col xs={12} sm={6}>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>Trạng thái</Typography.Text>
                  <div>
                    <Tag color={detail.within_budget ? "green" : "red"}>
                      {detail.within_budget ? "Trong ngân sách" : "Vượt ngân sách"}
                    </Tag>
                  </div>
                </Col>
              </Row>
              {(detail.budget_warnings || []).length > 0 && (
                <Alert
                  type="warning"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message="Cảnh báo ngân sách"
                  description={
                    <ul style={{ margin: 0, paddingLeft: 18 }}>
                      {(detail.budget_warnings || []).map((w, i) => <li key={i}>{w}</li>)}
                    </ul>
                  }
                />
              )}
              {detail.food_budget && detail.food_budget.has_budget && (
                <Alert
                  type="info"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message={`Ngân sách Ăn uống còn lại: ${formatVND(detail.food_budget.remaining)} cho ${detail.food_budget.days_left} ngày (≈ ${formatVND(detail.food_budget.remaining_per_day)}/ngày)`}
                />
              )}
              {detail.budget !== null && (
                <Progress
                  percent={Math.min((detail.estimated_cost / Math.max(detail.budget, 1)) * 100, 100)}
                  strokeColor={detail.within_budget ? "#6366f1" : "#ef4444"}
                  format={(p) => `${Math.round(p || 0)}% ngân sách`}
                  style={{ marginBottom: 12 }}
                />
              )}
              {detail.notes && detail.notes.startsWith("{") && (
                <Alert
                  type="info"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message="Giá trong thực đơn là giá ước tính từ dữ liệu thực phẩm đã nhập, không phải giá realtime."
                />
              )}
              <Space direction="vertical" style={{ width: "100%" }} size={16}>
                {grouped.map((g) => (
                  <div key={g.date}>
                    <Typography.Title level={5} style={{ marginBottom: 8 }}>
                      {dayjs(g.date).format("dddd, DD/MM/YYYY")}
                    </Typography.Title>
                    <Row gutter={[10, 10]}>
                      {g.items.map((it) => (
                        <Col xs={24} sm={12} xl={8} key={it.id}>
                          <Card size="small" style={{ height: "100%" }}>
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 6 }}>
                              <Tag color="blue">{MEAL_LABELS[it.meal_type] || it.meal_type}</Tag>
                              <Button
                                size="small"
                                type="link"
                                style={{ padding: 0 }}
                                onClick={() => {
                                  setSwapItem(it);
                                  setSwapRecipeId(undefined);
                                }}
                              >
                                Đổi món
                              </Button>
                            </div>
                            <Typography.Text strong style={{ display: "block", marginTop: 6 }}>
                              {it.name}
                            </Typography.Text>
                            <div style={{ fontSize: 12, marginTop: 4 }}>
                              <Typography.Text type="secondary">
                                {it.servings} khẩu phần
                                {it.cook_minutes ? ` · ${it.cook_minutes} phút` : ""}
                              </Typography.Text>
                            </div>
                            <div style={{ marginTop: 6 }}>
                              <Tag color={it.cost_is_estimated ? "gold" : "green"}>
                                {formatVND(it.estimated_cost)} {it.cost_is_estimated ? "(ước tính)" : ""}
                              </Tag>
                            </div>
                            {it.ingredients.length > 0 && (
                              <div style={{ marginTop: 6, fontSize: 11 }}>
                                <Typography.Text type="secondary">
                                  {it.ingredients.map((i) => `${i.name} ${i.quantity}${i.unit}`).join(", ")}
                                </Typography.Text>
                              </div>
                            )}
                          </Card>
                        </Col>
                      ))}
                    </Row>
                  </div>
                ))}
              </Space>
            </Card>
          </Col>
        )}
      </Row>

      {/* Modal tạo thực đơn */}
      <Modal
        title="Tạo thực đơn theo ngân sách"
        open={generateOpen}
        onCancel={() => setGenerateOpen(false)}
        onOk={submitGenerate}
        confirmLoading={generating}
        okText="Tạo thực đơn"
        cancelText="Hủy"
        width={680}
        destroyOnClose
      >
        <Form form={form} layout="vertical" requiredMark={false} preserve={false}>
          <Row gutter={12}>
            <Col xs={24} sm={8}>
              <Form.Item name="start_date" label="Ngày bắt đầu" rules={[{ required: true }]}>
                <DatePicker style={{ width: "100%" }} format="DD/MM/YYYY" />
              </Form.Item>
            </Col>
            <Col xs={12} sm={8}>
              <Form.Item name="days" label="Số ngày" rules={[{ required: true }]}>
                <Select options={[{ value: 1, label: "1 ngày" }, { value: 3, label: "3 ngày" }, { value: 7, label: "7 ngày" }]} />
              </Form.Item>
            </Col>
            <Col xs={12} sm={8}>
              <Form.Item name="people_count" label="Số người ăn" rules={[{ required: true }]}>
                <InputNumber style={{ width: "100%" }} min={1} max={30} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col xs={24} sm={12}>
              <Form.Item
                name="daily_budget"
                label="Ngân sách mỗi ngày (VNĐ) — để trống để dùng ngân sách Ăn uống còn lại"
                tooltip="Nếu để trống và bật 'Dùng ngân sách Ăn uống', hệ thống tự lấy phần còn lại của danh mục Ăn uống chia cho số ngày còn lại trong tháng. Nếu nhập cao hơn phần còn lại, hệ thống sẽ cảnh báo và hỏi bạn có muốn điều chỉnh không."
              >
                <InputNumber
                  style={{ width: "100%" }}
                  min={0}
                  step={10000}
                  placeholder="Tự động theo ngân sách Ăn uống"
                  formatter={(v) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : "")}
                  parser={(v) => Number((v || "").replace(/\./g, "")) as unknown as never}
                />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="max_cook_minutes" label="Thời gian nấu tối đa (phút)">
                <InputNumber style={{ width: "100%" }} min={5} max={240} step={5} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item
            name="use_food_budget"
            label="Dùng ngân sách danh mục Ăn uống"
            valuePropName="checked"
            tooltip="Ngân sách ăn uống là một danh mục trong ngân sách chi tiêu chung — không có ngân sách ăn uống riêng."
          >
            <Switch />
          </Form.Item>
          <Form.Item name="meal_types" label="Bữa cần lên kế hoạch" rules={[{ required: true, message: "Chọn ít nhất 1 bữa" }]}>
            <Select
              mode="multiple"
              options={[
                { value: "breakfast", label: "Bữa sáng" },
                { value: "lunch", label: "Bữa trưa" },
                { value: "dinner", label: "Bữa tối" },
              ]}
            />
          </Form.Item>
          <Form.Item name="available_ingredients" label="Nguyên liệu đang có" tooltip="Nhập tên nguyên liệu rồi nhấn Enter. Backend sẽ ưu tiên món dùng nguyên liệu này.">
            <Select mode="tags" placeholder="VD: trứng, cà chua, rau muống" tokenSeparators={[","]} open={false} />
          </Form.Item>
          <Row gutter={12}>
            <Col xs={24} sm={12}>
              <Form.Item name="preferred_foods" label="Sở thích món ăn">
                <Select mode="tags" placeholder="VD: trứng, cá" tokenSeparators={[","]} open={false} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="disliked_foods" label="Món không thích (sẽ tránh)">
                <Select mode="tags" placeholder="VD: hải sản" tokenSeparators={[","]} open={false} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col xs={24} sm={12}>
              <Form.Item name="goal" label="Mục tiêu ăn uống">
                <Input placeholder="VD: Ăn uống tiết kiệm, đủ chất" maxLength={120} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="title" label="Tên thực đơn">
                <Input placeholder="VD: Thực đơn tuần tiết kiệm" maxLength={200} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="use_ai" valuePropName="checked" style={{ marginBottom: 4 }}>
            <Select
              options={[
                { value: false, label: "Tối ưu bằng thuật toán backend (nhanh, không cần AI)" },
                { value: true, label: "Nhờ AI (Ollama) gợi ý thêm — backend vẫn tính lại chi phí" },
              ]}
            />
          </Form.Item>
          <Alert
            type="info"
            showIcon
            message="Chi phí được tính từ bảng giá thực phẩm trong database. Nếu nguyên liệu chưa có giá, hệ thống đánh dấu là giá ước tính."
          />
        </Form>
      </Modal>

      {/* Modal đổi món */}
      <Modal
        title={`Đổi món: ${swapItem?.name || ""}`}
        open={!!swapItem}
        onCancel={() => setSwapItem(null)}
        onOk={submitSwap}
        confirmLoading={swapping}
        okText="Đổi món"
        cancelText="Hủy"
        okButtonProps={{ disabled: !swapRecipeId }}
      >
        <Typography.Paragraph type="secondary">
          Chọn một món khác cùng loại bữa ({swapItem ? MEAL_LABELS[swapItem.meal_type] : ""}). Chi phí sẽ được backend tính lại.
        </Typography.Paragraph>
        <Select
          style={{ width: "100%" }}
          showSearch
          optionFilterProp="label"
          value={swapRecipeId}
          onChange={setSwapRecipeId}
          placeholder="Chọn món thay thế"
          options={swapCandidates.map((r) => ({
            value: r.id,
            label: `${r.name} — ${formatVND(r.estimated_cost)} · ${r.cook_minutes} phút`,
          }))}
        />
        {swapCandidates.length === 0 && (
          <Empty description="Không có món cùng loại bữa" style={{ marginTop: 12 }} />
        )}
      </Modal>
    </div>
  );
}
