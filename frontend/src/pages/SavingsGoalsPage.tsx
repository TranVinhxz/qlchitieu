import { useEffect, useState } from "react";
import { DeleteOutlined, EditOutlined, PlusOutlined, ThunderboltOutlined } from "@ant-design/icons";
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
  Typography,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { PageHeader } from "@/layouts/MainLayout";
import { goalApi, walletApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { useApi } from "@/hooks/useApi";
import { formatDate, formatVND } from "@/utils/format";
import type { SavingsGoal, Wallet } from "@/types";

export default function SavingsGoalsPage() {
  const { message } = App.useApp();
  const { data: goals, loading, reload } = useApi<SavingsGoal[]>(() => goalApi.list().then((r) => r.data));
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<SavingsGoal | null>(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();
  const [planResult, setPlanResult] = useState<{ goal: SavingsGoal; plan: string; aiAvailable: boolean } | null>(null);
  const [planLoading, setPlanLoading] = useState<string | null>(null);
  const [moneyGoal, setMoneyGoal] = useState<SavingsGoal | null>(null);
  const [moneyMode, setMoneyMode] = useState<"contribute" | "withdraw">("contribute");
  const [moneyModalOpen, setMoneyModalOpen] = useState(false);
  const [moneyForm] = Form.useForm();
  const [wallets, setWallets] = useState<Wallet[]>([]);

  useEffect(() => {
    walletApi.list(false).then((r) => setWallets(r.data)).catch(() => undefined);
  }, []);

  const openMoneyModal = (g: SavingsGoal, mode: "contribute" | "withdraw") => {
    setMoneyGoal(g);
    setMoneyMode(mode);
    moneyForm.resetFields();
    setMoneyModalOpen(true);
  };
  const submitMoney = async () => {
    if (!moneyGoal) return;
    try {
      const values = await moneyForm.validateFields();
      setSaving(true);
      if (moneyMode === "contribute") {
        await goalApi.contribute(moneyGoal.id, values.amount, values.wallet_id || null, values.note || "");
        message.success("Đã góp tiền vào quỹ");
      } else {
        await goalApi.withdraw(moneyGoal.id, values.amount, values.wallet_id || null, values.note || "");
        message.success("Đã rút tiền khỏi quỹ");
      }
      setMoneyGoal(null);
      setMoneyModalOpen(false);
      await reload();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không thực hiện được"));
    } finally {
      setSaving(false);
    }
  };

  const requestPlan = async (g: SavingsGoal) => {
    setPlanLoading(g.id);
    try {
      const { data } = await goalApi.plan(g.id);
      setPlanResult({ goal: g, plan: data.plan, aiAvailable: data.ai_available });
    } catch (e) {
      message.error(errorMessage(e, "Không tạo được kế hoạch tiết kiệm"));
    } finally {
      setPlanLoading(null);
    }
  };

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({ current_amount: 0 });
    setModalOpen(true);
  };

  const openEdit = (g: SavingsGoal) => {
    setEditing(g);
    form.setFieldsValue({
      name: g.name,
      target_amount: g.target_amount,
      current_amount: g.current_amount,
      deadline: g.deadline ? dayjs(g.deadline) : null,
      note: g.note,
    });
    setModalOpen(true);
  };

  const submit = async () => {
    try {
      const values = await form.validateFields();
      setSaving(true);
      const payload = {
        name: values.name,
        target_amount: values.target_amount,
        current_amount: values.current_amount || 0,
        deadline: values.deadline ? (values.deadline as Dayjs).format("YYYY-MM-DD") : null,
        note: values.note || "",
      };
      if (editing) {
        await goalApi.update(editing.id, payload);
        message.success("Đã cập nhật mục tiêu");
      } else {
        await goalApi.create(payload);
        message.success("Đã tạo mục tiêu tiết kiệm");
      }
      setModalOpen(false);
      await reload();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được mục tiêu"));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (g: SavingsGoal) => {
    try {
      await goalApi.remove(g.id);
      message.success("Đã xóa mục tiêu");
      await reload();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được mục tiêu"));
    }
  };

  const moneyInput = {
    formatter: (v: number | string | undefined) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : ""),
    parser: (v: string | undefined) => Number((v || "").replace(/\./g, "")) as unknown as number,
  };

  return (
    <div>
      <PageHeader
        title="Mục tiêu tiết kiệm"
        subtitle="Đặt mục tiêu và theo dõi tiến độ tiết kiệm mỗi tháng"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            Tạo mục tiêu
          </Button>
        }
      />

      {!loading && (goals || []).length === 0 ? (
        <Card>
          <Empty description="Bạn chưa có mục tiêu tiết kiệm nào">
            <Button type="primary" onClick={openCreate}>Tạo mục tiêu đầu tiên</Button>
          </Empty>
        </Card>
      ) : (
        <Row gutter={[16, 16]}>
          {(goals || []).map((g) => (
            <Col xs={24} md={12} xl={8} key={g.id}>
              <Card
                title={<Typography.Text strong>{g.name}</Typography.Text>}
                extra={
                  <Space size={2}>
                    <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openEdit(g)} aria-label="Sửa" />
                    <Popconfirm title="Xóa mục tiêu này?" onConfirm={() => remove(g)} okText="Xóa" cancelText="Hủy">
                      <Button type="text" size="small" danger icon={<DeleteOutlined />} aria-label="Xóa" />
                    </Popconfirm>
                  </Space>
                }
              >
                <div style={{ textAlign: "center", marginBottom: 8 }}>
                  <Progress
                    type="dashboard"
                    percent={Math.round(g.progress_percent)}
                    size={130}
                    strokeColor={g.progress_percent >= 100 ? "#10b981" : "#6366f1"}
                    format={(p) => (
                      <div>
                        <div style={{ fontSize: 22, fontWeight: 700 }}>{p}%</div>
                        <div style={{ fontSize: 11, color: "#94a3b8" }}>tiến độ</div>
                      </div>
                    )}
                  />
                </div>
                <Row gutter={8}>
                  <Col span={12}>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>Mục tiêu</Typography.Text>
                    <div><Typography.Text strong>{formatVND(g.target_amount)}</Typography.Text></div>
                  </Col>
                  <Col span={12}>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>Đã tiết kiệm</Typography.Text>
                    <div><Typography.Text strong style={{ color: "#10b981" }}>{formatVND(g.current_amount)}</Typography.Text></div>
                  </Col>
                  <Col span={12} style={{ marginTop: 8 }}>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>Còn thiếu</Typography.Text>
                    <div><Typography.Text strong style={{ color: "#ef4444" }}>{formatVND(g.remaining)}</Typography.Text></div>
                  </Col>
                  <Col span={12} style={{ marginTop: 8 }}>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>Hạn hoàn thành</Typography.Text>
                    <div><Typography.Text strong>{formatDate(g.deadline)}</Typography.Text></div>
                  </Col>
                </Row>
                {g.monthly_required !== null && (
                  <div
                    style={{
                      marginTop: 12,
                      padding: "10px 12px",
                      borderRadius: 10,
                      background: "rgba(99,102,241,0.08)",
                    }}
                  >
                    <Typography.Text>
                      Cần tiết kiệm <b>{formatVND(g.monthly_required)}</b> mỗi tháng
                      {g.months_left !== null ? ` trong ${g.months_left} tháng tới` : ""}.
                    </Typography.Text>
                  </div>
                )}
                {g.note && (
                  <Typography.Paragraph type="secondary" style={{ marginTop: 10, marginBottom: 0, fontSize: 12 }}>
                    {g.note}
                  </Typography.Paragraph>
                )}
                <Button
                  block
                  style={{ marginTop: 12 }}
                  icon={<ThunderboltOutlined />}
                  loading={planLoading === g.id}
                  onClick={() => void requestPlan(g)}
                >
                  AI đề xuất kế hoạch tiết kiệm
                </Button>
                <Row gutter={8} style={{ marginTop: 8 }}>
                  <Col span={12}>
                    <Button block onClick={() => openMoneyModal(g, "contribute")}>Góp tiền</Button>
                  </Col>
                  <Col span={12}>
                    <Button block onClick={() => openMoneyModal(g, "withdraw")}>Rút tiền</Button>
                  </Col>
                </Row>
              </Card>
            </Col>
          ))}
        </Row>
      )}

      <Modal
        title={editing ? "Sửa mục tiêu tiết kiệm" : "Tạo mục tiêu tiết kiệm"}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={submit}
        confirmLoading={saving}
        okText={editing ? "Cập nhật" : "Tạo"}
        cancelText="Hủy"
        destroyOnClose
      >
        <Form form={form} layout="vertical" requiredMark={false} preserve={false}>
          <Form.Item name="name" label="Tên mục tiêu" rules={[{ required: true, message: "Nhập tên mục tiêu" }, { max: 150 }]}>
            <Input placeholder="VD: Mua laptop, Quỹ dự phòng..." />
          </Form.Item>
          <Row gutter={12}>
            <Col xs={24} sm={12}>
              <Form.Item name="target_amount" label="Số tiền mục tiêu (VNĐ)" rules={[{ required: true, message: "Nhập số tiền mục tiêu" }]}>
                <InputNumber style={{ width: "100%" }} min={1000} step={100000} placeholder="15.000.000" {...moneyInput} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="current_amount" label="Đã tiết kiệm (VNĐ)">
                <InputNumber style={{ width: "100%" }} min={0} step={100000} placeholder="0" {...moneyInput} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="deadline" label="Thời hạn hoàn thành">
            <DatePicker style={{ width: "100%" }} format="DD/MM/YYYY" disabledDate={(d) => d.isBefore(dayjs().startOf("day"))} />
          </Form.Item>
          <Form.Item name="note" label="Ghi chú" rules={[{ max: 1000 }]}>
            <Input.TextArea rows={2} placeholder="Không bắt buộc" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={planResult ? `Kế hoạch tiết kiệm: ${planResult.goal.name}` : ""}
        open={!!planResult}
        onCancel={() => setPlanResult(null)}
        footer={<Button type="primary" onClick={() => setPlanResult(null)}>Đóng</Button>}
        width={640}
      >
        {planResult && (
          <>
            <Alert
              style={{ marginBottom: 12 }}
              type={planResult.aiAvailable ? "success" : "warning"}
              showIcon
              message={planResult.aiAvailable ? "Đề xuất bởi AI (Ollama) dựa trên dữ liệu thực tế" : "AI chưa phản hồi — kế hoạch do backend tính"}
              description={`Còn thiếu ${formatVND(planResult.goal.remaining)}${
                planResult.goal.monthly_required !== null
                  ? ` · cần ${formatVND(planResult.goal.monthly_required)}/tháng trong ${planResult.goal.months_left} tháng`
                  : ""
              }.`}
            />
            {planLoading && !planResult ? <Spin /> : (
              <Typography.Paragraph style={{ whiteSpace: "pre-wrap", lineHeight: 1.7 }}>{planResult.plan}</Typography.Paragraph>
            )}
          </>
        )}
      </Modal>

      <Modal
        title={moneyGoal ? `${moneyMode === "contribute" ? "Góp tiền vào quỹ" : "Rút tiền khỏi quỹ"}: ${moneyGoal.name}` : ""}
        open={moneyModalOpen}
        onCancel={() => setMoneyModalOpen(false)}
        onOk={submitMoney}
        confirmLoading={saving}
        okText={moneyMode === "contribute" ? "Góp tiền" : "Rút tiền"}
        cancelText="Hủy"
        destroyOnClose
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="Góp/rút quỹ tiết kiệm không được tính là thu nhập hay chi tiêu."
          description="Nếu chọn ví nguồn, tiền sẽ được chuyển từ ví đó sang ví tiết kiệm (chuyển ví nội bộ, tổng tài sản không đổi)."
        />
        <Form form={moneyForm} layout="vertical" requiredMark={false} preserve={false}>
          <Form.Item name="amount" label="Số tiền (VNĐ)" rules={[{ required: true, message: "Nhập số tiền" }]}>
            <InputNumber
              style={{ width: "100%" }}
              min={1000}
              step={50000}
              formatter={(v) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : "")}
              parser={(v) => Number((v || "").replace(/\./g, "")) as unknown as never}
            />
          </Form.Item>
          <Form.Item name="wallet_id" label="Ví nguồn (khi góp) / ví nhận (khi rút)" tooltip="Không bắt buộc — nếu bỏ trống chỉ cập nhật số tiền của quỹ">
            <Select
              allowClear
              placeholder="Không chọn ví"
              options={wallets.map((w) => ({ value: w.id, label: `${w.name} — ${formatVND(w.balance)}` }))}
            />
          </Form.Item>
          <Form.Item name="note" label="Ghi chú">
            <Input placeholder="Không bắt buộc" maxLength={200} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
