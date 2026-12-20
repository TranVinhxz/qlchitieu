import { useEffect, useMemo, useState } from "react";
import {
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  WalletOutlined,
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
  Segmented,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip as ReTooltip,
  XAxis,
  YAxis,
} from "recharts";
import dayjs, { type Dayjs } from "dayjs";
import { PageHeader } from "@/layouts/MainLayout";
import { budgetApi, categoryApi, transferApi, walletApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { useApi } from "@/hooks/useApi";
import { BUDGET_STATUS_LABELS, formatDate, formatVND, monthLabel, todayISO } from "@/utils/format";
import type { Budget, BudgetCompare, Category, Transfer, Wallet, WalletType } from "@/types";

const STATUS_COLORS: Record<string, string> = {
  ok: "#6366f1",
  warning: "#f59e0b",
  critical: "#f97316",
  exceeded: "#ef4444",
};

const WALLET_TYPE_LABELS: Record<string, string> = {
  cash: "Tiền mặt",
  bank: "Ngân hàng",
  ewallet: "Ví điện tử",
  savings: "Tiết kiệm",
  custom: "Khác",
};

const WALLET_TYPE_COLORS: Record<string, string> = {
  cash: "#10b981",
  bank: "#6366f1",
  ewallet: "#f59e0b",
  savings: "#0ea5e9",
  custom: "#94a3b8",
};

export default function BudgetsPage() {
  const { message } = App.useApp();
  const [month, setMonth] = useState<Dayjs>(dayjs());
  const monthStr = month.format("YYYY-MM");
  const [categories, setCategories] = useState<Category[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Budget | null>(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();
  const [tab, setTab] = useState<"budgets" | "wallets">("budgets");

  // --- ví ---
  const { data: wallets, reload: reloadWallets } = useApi<Wallet[]>(() => walletApi.list().then((r) => r.data));
  const { data: transfers, reload: reloadTransfers } = useApi<Transfer[]>(() => transferApi.list(undefined, 30).then((r) => r.data));
  const [walletModal, setWalletModal] = useState(false);
  const [editingWallet, setEditingWallet] = useState<Wallet | null>(null);
  const [walletForm] = Form.useForm();
  const [transferModal, setTransferModal] = useState(false);
  const [transferForm] = Form.useForm();

  const { data: budgets, loading, reload } = useApi<Budget[]>(
    () => budgetApi.list(monthStr).then((r) => r.data),
    [monthStr]
  );
  const { data: compare } = useApi<BudgetCompare[]>(
    () => budgetApi.compare(monthStr, 4).then((r) => r.data),
    [monthStr]
  );

  useEffect(() => {
    categoryApi.list("expense").then((r) => setCategories(r.data)).catch(() => undefined);
  }, []);

  const expenseCategories = useMemo(() => categories.filter((c) => c.type === "expense"), [categories]);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    setModalOpen(true);
  };

  const openEdit = (b: Budget) => {
    setEditing(b);
    form.setFieldsValue({ category_id: b.category_id, amount: b.amount });
    setModalOpen(true);
  };

  const submit = async () => {
    try {
      const values = await form.validateFields();
      setSaving(true);
      if (editing) {
        await budgetApi.update(editing.id, { amount: values.amount });
        message.success("Đã cập nhật ngân sách");
      } else {
        await budgetApi.create({
          category_id: values.category_id || null,
          month: monthStr,
          amount: values.amount,
        });
        message.success("Đã thiết lập ngân sách");
      }
      setModalOpen(false);
      await reload();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được ngân sách"));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (b: Budget) => {
    try {
      await budgetApi.remove(b.id);
      message.success("Đã xóa ngân sách");
      await reload();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được ngân sách"));
    }
  };

  // --- ví handlers ---
  const openWalletModal = (w?: Wallet) => {
    setEditingWallet(w || null);
    walletForm.resetFields();
    if (w) {
      walletForm.setFieldsValue({ name: w.name, wallet_type: w.wallet_type, initial_balance: w.initial_balance });
    } else {
      walletForm.setFieldsValue({ wallet_type: "cash", initial_balance: 0 });
    }
    setWalletModal(true);
  };

  const submitWallet = async () => {
    try {
      const values = await walletForm.validateFields();
      setSaving(true);
      if (editingWallet) {
        await walletApi.patch(editingWallet.id, values);
        message.success("Đã cập nhật ví");
      } else {
        await walletApi.create(values);
        message.success("Đã tạo ví");
      }
      setWalletModal(false);
      await reloadWallets();
      await reload();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được ví"));
    } finally {
      setSaving(false);
    }
  };

  const toggleWalletActive = async (w: Wallet) => {
    try {
      await walletApi.patch(w.id, { is_active: !w.is_active });
      message.success(w.is_active ? "Đã ẩn ví" : "Đã kích hoạt lại ví");
      await reloadWallets();
      await reload();
    } catch (e) {
      message.error(errorMessage(e, "Không cập nhật được ví"));
    }
  };

  const removeWallet = async (w: Wallet) => {
    try {
      await walletApi.remove(w.id);
      message.success("Đã xóa ví");
      await reloadWallets();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được ví"));
    }
  };

  const openTransfer = () => {
    transferForm.resetFields();
    transferForm.setFieldsValue({ transfer_date: dayjs(), note: "" });
    setTransferModal(true);
  };

  const submitTransfer = async () => {
    try {
      const values = await transferForm.validateFields();
      setSaving(true);
      await transferApi.create({
        source_wallet_id: values.source_wallet_id,
        destination_wallet_id: values.destination_wallet_id,
        amount: values.amount,
        transfer_date: (values.transfer_date as Dayjs).format("YYYY-MM-DD"),
        note: values.note || "",
      });
      message.success("Đã chuyển tiền giữa các ví");
      setTransferModal(false);
      await reloadWallets();
      await reloadTransfers();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không chuyển được tiền"));
    } finally {
      setSaving(false);
    }
  };

  const reverseTransfer = async (t: Transfer) => {
    try {
      await transferApi.reverse(t.id);
      message.success("Đã hoàn tác chuyển ví");
      await reloadWallets();
      await reloadTransfers();
    } catch (e) {
      message.error(errorMessage(e, "Không hoàn tác được"));
    }
  };

  const totalBudget = (budgets || []).filter((b) => b.category_id !== null).reduce((s, b) => s + b.amount, 0);
  const totalSpent = (budgets || []).filter((b) => b.category_id !== null).reduce((s, b) => s + b.spent, 0);
  const totalAssets = (wallets || []).filter((w) => w.is_active).reduce((s, w) => s + w.balance, 0);
  const activeWallets = (wallets || []).filter((w) => w.is_active);

  const chartData = useMemo(
    () =>
      (compare || []).map((c) => ({
        month: c.month.slice(5) + "/" + c.month.slice(2, 4),
        budget: c.total_budget,
        spent: c.total_spent,
      })),
    [compare]
  );

  const usedCategories = new Set((budgets || []).map((b) => b.category_id));

  const moneyInput = {
    formatter: (v: number | string | undefined) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : ""),
    parser: (v: string | undefined) => Number((v || "").replace(/\./g, "")) as unknown as number,
  };

  return (
    <div>
      <PageHeader
        title="Ví & Ngân sách"
        subtitle="Quản lý nhiều ví cá nhân, chuyển tiền giữa các ví và hạn mức chi tiêu theo danh mục"
        extra={
          <Space wrap>
            <Segmented
              value={tab}
              onChange={(v) => setTab(v as "budgets" | "wallets")}
              options={[
                { value: "budgets", label: "Ngân sách" },
                { value: "wallets", label: "Ví của tôi" },
              ]}
            />
            {tab === "budgets" ? (
              <>
                <DatePicker picker="month" value={month} onChange={(v) => v && setMonth(v)} allowClear={false} format="MM/YYYY" />
                <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
                  Thêm ngân sách
                </Button>
              </>
            ) : (
              <>
                <Button icon={<WalletOutlined />} onClick={openTransfer}>
                  Chuyển ví
                </Button>
                <Button type="primary" icon={<PlusOutlined />} onClick={() => openWalletModal()}>
                  Thêm ví
                </Button>
              </>
            )}
          </Space>
        }
      />

      {tab === "budgets" ? (
        <>
          <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
            <Col xs={12} md={6}>
              <Card size="small">
                <Statistic title={`Tổng ngân sách ${monthLabel(monthStr)}`} value={totalBudget} formatter={(v) => formatVND(Number(v))} />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card size="small">
                <Statistic title="Đã sử dụng" value={totalSpent} formatter={(v) => formatVND(Number(v))} valueStyle={{ color: "#ef4444" }} />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card size="small">
                <Statistic
                  title="Còn lại"
                  value={totalBudget - totalSpent}
                  formatter={(v) => formatVND(Number(v))}
                  valueStyle={{ color: totalBudget - totalSpent >= 0 ? "#10b981" : "#ef4444" }}
                />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card size="small">
                <Statistic
                  title="Tỷ lệ đã dùng"
                  value={totalBudget > 0 ? Math.round((totalSpent / totalBudget) * 100) : 0}
                  suffix="%"
                  valueStyle={{ color: totalSpent > totalBudget ? "#ef4444" : "#6366f1" }}
                />
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]}>
            <Col xs={24} lg={16}>
              <Card title={`Ngân sách ${monthLabel(monthStr)}`}>
                {(budgets || []).length === 0 && !loading ? (
                  <Empty description="Chưa thiết lập ngân sách cho tháng này">
                    <Button type="primary" onClick={openCreate}>Thiết lập ngân sách</Button>
                  </Empty>
                ) : (
                  <Table
                    rowKey="id"
                    loading={loading}
                    pagination={false}
                    dataSource={budgets || []}
                    scroll={{ x: 760 }}
                    columns={[
                      {
                        title: "Danh mục",
                        dataIndex: "category_name",
                        width: 160,
                        render: (name: string, row) => (
                          <Space>
                            <span style={{ width: 10, height: 10, borderRadius: 3, background: row.category_color || "#6366f1", display: "inline-block" }} />
                            <Typography.Text strong>{name}</Typography.Text>
                            {name === "Ăn uống" && <Tag color="orange">Dùng cho thực đơn</Tag>}
                          </Space>
                        ),
                      },
                      {
                        title: "Tiến độ",
                        key: "progress",
                        width: 280,
                        render: (_, row) => (
                          <div>
                            <Progress
                              percent={Math.min(row.percent, 100)}
                              showInfo={false}
                              strokeColor={STATUS_COLORS[row.status]}
                              status={row.status === "exceeded" ? "exception" : "normal"}
                            />
                            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                              {formatVND(row.spent)} / {formatVND(row.amount)} ({row.percent.toFixed(0)}%)
                            </Typography.Text>
                          </div>
                        ),
                      },
                      {
                        title: "Còn lại",
                        dataIndex: "remaining",
                        align: "right",
                        width: 120,
                        render: (v: number) => (
                          <Typography.Text strong type={v < 0 ? "danger" : undefined}>
                            {v < 0 ? `-${formatVND(Math.abs(v))}` : formatVND(v)}
                          </Typography.Text>
                        ),
                      },
                      {
                        title: "Trạng thái",
                        key: "status",
                        width: 170,
                        render: (_, row) => (
                          <Space direction="vertical" size={2}>
                            <Tag color={row.status === "ok" ? "blue" : row.status === "warning" ? "gold" : row.status === "critical" ? "orange" : "red"}>
                              {BUDGET_STATUS_LABELS[row.status]}
                            </Tag>
                            {row.warnings.map((w) => (
                              <Typography.Text key={w} type="secondary" style={{ fontSize: 11 }}>
                                <WarningOutlined /> Ngưỡng {w}%
                              </Typography.Text>
                            ))}
                          </Space>
                        ),
                      },
                      {
                        title: "",
                        key: "actions",
                        width: 90,
                        render: (_, row) => (
                          <Space size={2}>
                            <Button type="text" size="small" icon={<EditOutlined />} onClick={() => openEdit(row)} aria-label="Sửa" />
                            <Popconfirm title="Xóa ngân sách này?" onConfirm={() => remove(row)} okText="Xóa" cancelText="Hủy">
                              <Button type="text" size="small" danger icon={<DeleteOutlined />} aria-label="Xóa" />
                            </Popconfirm>
                          </Space>
                        ),
                      },
                    ]}
                  />
                )}
              </Card>
            </Col>
            <Col xs={24} lg={8}>
              <Card title="So sánh ngân sách các tháng">
                {chartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height={260}>
                    <BarChart data={chartData} margin={{ top: 10, right: 8, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.25)" />
                      <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                      <YAxis tickFormatter={(v) => `${Math.round(Number(v) / 1_000_000)}tr`} tick={{ fontSize: 12 }} />
                      <ReTooltip formatter={(v: number, name: string) => [formatVND(Number(v)), name === "budget" ? "Ngân sách" : "Đã chi"]} />
                      <Legend formatter={(v) => (v === "budget" ? "Ngân sách" : "Đã chi")} />
                      <Bar dataKey="budget" fill="#6366f1" radius={[5, 5, 0, 0]} maxBarSize={30} />
                      <Bar dataKey="spent" fill="#f59e0b" radius={[5, 5, 0, 0]} maxBarSize={30} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <Empty description="Chưa có dữ liệu" />
                )}
              </Card>
              <Alert
                style={{ marginTop: 16 }}
                type="info"
                showIcon
                message="Ngân sách Ăn uống dùng chung cho thực đơn"
                description="Không có ngân sách ăn uống riêng. Kế hoạch bữa ăn tự động lấy hạn mức còn lại của danh mục Ăn uống trong tháng này."
              />
            </Col>
          </Row>
        </>
      ) : (
        <>
          <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
            <Col xs={12} md={8}>
              <Card size="small">
                <Statistic title="Tổng tài sản" value={totalAssets} formatter={(v) => formatVND(Number(v))} valueStyle={{ color: "#6366f1" }} />
              </Card>
            </Col>
            <Col xs={12} md={8}>
              <Card size="small">
                <Statistic title="Số ví đang hoạt động" value={activeWallets.length} suffix="ví" />
              </Card>
            </Col>
            <Col xs={24} md={8}>
              <Card size="small">
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>Chuyển ví không tính là thu nhập/chi tiêu, tổng tài sản không đổi.</Typography.Text>
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]}>
            {(wallets || []).map((w) => (
              <Col xs={24} sm={12} lg={8} key={w.id}>
                <Card
                  style={{ opacity: w.is_active ? 1 : 0.6 }}
                  title={
                    <Space>
                      <span style={{ width: 10, height: 10, borderRadius: 3, background: WALLET_TYPE_COLORS[w.wallet_type] || "#94a3b8", display: "inline-block" }} />
                      <Typography.Text strong>{w.name}</Typography.Text>
                      {!w.is_active && <Tag>Đã ẩn</Tag>}
                    </Space>
                  }
                  extra={
                    <Tag color={WALLET_TYPE_COLORS[w.wallet_type] ? "default" : "default"}>
                      {WALLET_TYPE_LABELS[w.wallet_type] || w.wallet_type}
                    </Tag>
                  }
                  actions={[
                    <Button key="edit" type="link" size="small" icon={<EditOutlined />} onClick={() => openWalletModal(w)}>Sửa</Button>,
                    <Button key="toggle" type="link" size="small" onClick={() => toggleWalletActive(w)}>
                      {w.is_active ? "Ẩn ví" : "Kích hoạt"}
                    </Button>,
                    <Popconfirm key="del" title="Xóa ví này?" onConfirm={() => removeWallet(w)} okText="Xóa" cancelText="Hủy">
                      <Button type="link" size="small" danger icon={<DeleteOutlined />}>Xóa</Button>
                    </Popconfirm>,
                  ]}
                >
                  <Statistic
                    value={w.balance}
                    formatter={(v) => formatVND(Number(v))}
                    valueStyle={{ fontSize: 24, color: w.balance < 0 ? "#ef4444" : undefined }}
                  />
                  <Row gutter={8} style={{ marginTop: 8, fontSize: 12 }}>
                    <Col span={12}>
                      <Typography.Text type="secondary">Thu: </Typography.Text>
                      <Typography.Text style={{ color: "#10b981" }}>{formatVND(w.income_total)}</Typography.Text>
                    </Col>
                    <Col span={12}>
                      <Typography.Text type="secondary">Chi: </Typography.Text>
                      <Typography.Text style={{ color: "#ef4444" }}>{formatVND(w.expense_total)}</Typography.Text>
                    </Col>
                    <Col span={12}>
                      <Typography.Text type="secondary">Chuyển vào: </Typography.Text>
                      <Typography.Text>{formatVND(w.transfer_in_total)}</Typography.Text>
                    </Col>
                    <Col span={12}>
                      <Typography.Text type="secondary">Chuyển ra: </Typography.Text>
                      <Typography.Text>{formatVND(w.transfer_out_total)}</Typography.Text>
                    </Col>
                  </Row>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    Số dư ban đầu: {formatVND(w.initial_balance)}
                  </Typography.Text>
                </Card>
              </Col>
            ))}
            {(wallets || []).length === 0 && (
              <Col span={24}>
                <Card><Empty description="Chưa có ví nào"><Button type="primary" onClick={() => openWalletModal()}>Tạo ví đầu tiên</Button></Empty></Card>
              </Col>
            )}
          </Row>

          <Card title="Lịch sử chuyển ví" style={{ marginTop: 16 }}>
            {(transfers || []).length === 0 ? (
              <Empty description="Chưa có giao dịch chuyển ví nào" />
            ) : (
              <Table
                rowKey="id"
                size="small"
                pagination={{ pageSize: 8 }}
                dataSource={transfers || []}
                scroll={{ x: 720 }}
                columns={[
                  { title: "Ngày", dataIndex: "transfer_date", width: 110, render: (v: string) => formatDate(v) },
                  { title: "Từ ví", dataIndex: "source_wallet_name", render: (v: string) => v || "—" },
                  { title: "Sang ví", dataIndex: "destination_wallet_name", render: (v: string) => v || "—" },
                  { title: "Số tiền", dataIndex: "amount", align: "right", render: (v: number) => formatVND(v) },
                  { title: "Ghi chú", dataIndex: "note", ellipsis: true },
                  {
                    title: "Trạng thái",
                    dataIndex: "status",
                    width: 110,
                    render: (v: string) => <Tag color={v === "completed" ? "green" : v === "reversed" ? "default" : "orange"}>{v === "completed" ? "Hoàn tất" : v === "reversed" ? "Đã hoàn tác" : v}</Tag>,
                  },
                  {
                    title: "",
                    key: "actions",
                    width: 90,
                    render: (_, row) =>
                      row.status === "completed" ? (
                        <Popconfirm title="Hoàn tác giao dịch chuyển ví này?" onConfirm={() => reverseTransfer(row)} okText="Hoàn tác" cancelText="Hủy">
                          <Button size="small" type="link">Hoàn tác</Button>
                        </Popconfirm>
                      ) : null,
                  },
                ]}
              />
            )}
          </Card>
        </>
      )}

      <Modal
        title={editing ? "Sửa ngân sách" : `Thêm ngân sách ${monthLabel(monthStr)}`}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={submit}
        confirmLoading={saving}
        okText={editing ? "Cập nhật" : "Thêm"}
        cancelText="Hủy"
        destroyOnClose
      >
        <Form form={form} layout="vertical" requiredMark={false} preserve={false}>
          <Form.Item
            name="category_id"
            label="Danh mục chi tiêu"
            rules={[{ required: true, message: "Chọn danh mục" }]}
            tooltip="Ngân sách áp dụng cho một danh mục chi tiêu trong tháng đang chọn"
          >
            <Select
              placeholder="Chọn danh mục"
              disabled={!!editing}
              options={expenseCategories.map((c) => ({
                value: c.id,
                label: usedCategories.has(c.id) && !editing ? `${c.name} (đã có ngân sách)` : c.name,
                disabled: usedCategories.has(c.id) && !editing,
              }))}
            />
          </Form.Item>
          <Form.Item name="amount" label="Số tiền ngân sách (VNĐ)" rules={[{ required: true, message: "Nhập số tiền ngân sách" }]}>
            <InputNumber style={{ width: "100%" }} min={1000} step={50000} {...moneyInput} placeholder="VD: 2.000.000" />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal ví */}
      <Modal
        title={editingWallet ? "Sửa ví" : "Thêm ví mới"}
        open={walletModal}
        onCancel={() => setWalletModal(false)}
        onOk={submitWallet}
        confirmLoading={saving}
        okText={editingWallet ? "Cập nhật" : "Tạo ví"}
        cancelText="Hủy"
        destroyOnClose
      >
        <Form form={walletForm} layout="vertical" requiredMark={false} preserve={false}>
          <Form.Item name="name" label="Tên ví" rules={[{ required: true, message: "Nhập tên ví" }, { max: 120 }]}>
            <Input placeholder="VD: Vietcombank, MoMo, Tiền mặt..." />
          </Form.Item>
          <Form.Item name="wallet_type" label="Loại ví" rules={[{ required: true }]}>
            <Select
              options={Object.entries(WALLET_TYPE_LABELS).map(([value, label]) => ({ value, label }))}
            />
          </Form.Item>
          <Form.Item
            name="initial_balance"
            label="Số dư ban đầu (VNĐ)"
            tooltip="Số tiền hiện có trong ví khi bắt đầu theo dõi. Không phải thu nhập."
          >
            <InputNumber style={{ width: "100%" }} min={0} step={100000} {...moneyInput} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal chuyển ví */}
      <Modal
        title="Chuyển tiền giữa các ví"
        open={transferModal}
        onCancel={() => setTransferModal(false)}
        onOk={submitTransfer}
        confirmLoading={saving}
        okText="Chuyển tiền"
        cancelText="Hủy"
        destroyOnClose
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="Chuyển ví không được tính là thu nhập hay chi tiêu; tổng tài sản không thay đổi."
        />
        <Form form={transferForm} layout="vertical" requiredMark={false} preserve={false}>
          <Form.Item name="source_wallet_id" label="Ví nguồn" rules={[{ required: true, message: "Chọn ví nguồn" }]}>
            <Select
              placeholder="Chọn ví nguồn"
              options={activeWallets.map((w) => ({ value: w.id, label: `${w.name} — ${formatVND(w.balance)}` }))}
            />
          </Form.Item>
          <Form.Item name="destination_wallet_id" label="Ví nhận" rules={[{ required: true, message: "Chọn ví nhận" }]}>
            <Select
              placeholder="Chọn ví nhận"
              options={activeWallets.map((w) => ({ value: w.id, label: w.name }))}
            />
          </Form.Item>
          <Row gutter={12}>
            <Col xs={24} sm={12}>
              <Form.Item name="amount" label="Số tiền (VNĐ)" rules={[{ required: true, message: "Nhập số tiền" }]}>
                <InputNumber style={{ width: "100%" }} min={1000} step={50000} {...moneyInput} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="transfer_date" label="Ngày chuyển" rules={[{ required: true }]}>
                <DatePicker style={{ width: "100%" }} format="DD/MM/YYYY" disabledDate={(d) => d.isAfter(dayjs().endOf("day"))} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="note" label="Ghi chú">
            <Input placeholder="Không bắt buộc" maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
