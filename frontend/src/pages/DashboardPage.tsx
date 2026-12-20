import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertOutlined,
  ArrowDownOutlined,
  ArrowUpOutlined,
  BulbOutlined,
  FileImageOutlined,
  PlusOutlined,
  RiseOutlined,
  RobotOutlined,
  SendOutlined,
  WalletOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Avatar,
  Button,
  Card,
  Col,
  DatePicker,
  Empty,
  Input,
  List,
  Progress,
  Row,
  Skeleton,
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
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as ReTooltip,
  XAxis,
  YAxis,
} from "recharts";
import dayjs, { type Dayjs } from "dayjs";
import { PageHeader } from "@/layouts/MainLayout";
import { dashboardApi } from "@/services/api";
import { useApi } from "@/hooks/useApi";
import { formatVND, monthLabel } from "@/utils/format";
import type { DashboardData } from "@/types";

export default function DashboardPage() {
  const navigate = useNavigate();
  const [month, setMonth] = useState<Dayjs>(dayjs());
  const [askText, setAskText] = useState("");
  const monthStr = month.format("YYYY-MM");
  const { data, loading, error, reload } = useApi<DashboardData>(
    () => dashboardApi.get(monthStr).then((r) => r.data),
    [monthStr]
  );

  const askAI = () => {
    const q = askText.trim();
    navigate(q ? `/chat?q=${encodeURIComponent(q)}` : "/chat");
  };

  return (
    <div>
      <PageHeader
        title="Tổng quan"
        subtitle={`Xin chào! Đây là tình hình tài chính của bạn — ${monthLabel(monthStr)}`}
        extra={
          <Space wrap>
            <DatePicker
              picker="month"
              value={month}
              onChange={(v) => v && setMonth(v)}
              allowClear={false}
              format="MM/YYYY"
            />
            <Button icon={<PlusOutlined />} type="primary" onClick={() => navigate("/transactions?new=1")}>
              Thêm giao dịch
            </Button>
            <Button icon={<FileImageOutlined />} onClick={() => navigate("/receipts")}>
              Quét hóa đơn
            </Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message={error} action={<Button size="small" onClick={() => void reload()}>Thử lại</Button>} style={{ marginBottom: 16 }} />}

      {loading && !data ? (
        <Row gutter={[16, 16]}>
          {[0, 1, 2, 3].map((i) => (
            <Col xs={24} sm={12} lg={6} key={i}>
              <Card><Skeleton active paragraph={{ rows: 1 }} /></Card>
            </Col>
          ))}
          <Col span={24}><Card><Skeleton active paragraph={{ rows: 6 }} /></Card></Col>
        </Row>
      ) : data ? (
        <>
          <Row gutter={[16, 16]}>
            <Col xs={24} sm={12} lg={6}>
              <Card>
                <Statistic
                  title="Tổng thu nhập"
                  value={data.total_income}
                  precision={0}
                  suffix="đ"
                  prefix={<ArrowUpOutlined style={{ color: "#10b981" }} />}
                  valueStyle={{ color: "#10b981" }}
                  formatter={(v) => formatVND(Number(v), false)}
                />
                {data.previous_month.income_change_percent !== null && (
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    So với tháng trước: {data.previous_month.income_change_percent >= 0 ? "+" : ""}
                    {data.previous_month.income_change_percent}%
                  </Typography.Text>
                )}
              </Card>
            </Col>
            <Col xs={24} sm={12} lg={6}>
              <Card>
                <Statistic
                  title="Tổng chi tiêu"
                  value={data.total_expense}
                  precision={0}
                  suffix="đ"
                  prefix={<ArrowDownOutlined style={{ color: "#ef4444" }} />}
                  valueStyle={{ color: "#ef4444" }}
                  formatter={(v) => formatVND(Number(v), false)}
                />
                {data.previous_month.expense_change_percent !== null && (
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    So với tháng trước: {data.previous_month.expense_change_percent >= 0 ? "+" : ""}
                    {data.previous_month.expense_change_percent}%
                  </Typography.Text>
                )}
              </Card>
            </Col>
            <Col xs={24} sm={12} lg={6}>
              <Card>
                <Statistic
                  title="Số dư"
                  value={data.balance}
                  precision={0}
                  suffix="đ"
                  prefix={<WalletOutlined style={{ color: data.balance >= 0 ? "#6366f1" : "#ef4444" }} />}
                  valueStyle={{ color: data.balance >= 0 ? "#6366f1" : "#ef4444" }}
                  formatter={(v) => formatVND(Number(v), false)}
                />
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  Thu nhập − chi tiêu
                </Typography.Text>
              </Card>
            </Col>
            <Col xs={24} sm={12} lg={6}>
              <Card>
                <Statistic
                  title="Tỷ lệ tiết kiệm"
                  value={data.savings_rate}
                  precision={1}
                  suffix="%"
                  prefix={<RiseOutlined style={{ color: "#f59e0b" }} />}
                  valueStyle={{ color: "#f59e0b" }}
                />
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  (Thu − Chi) / Thu nhập
                </Typography.Text>
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
            <Col xs={24} lg={15}>
              <Card title={`Biểu đồ thu chi 6 tháng (đến ${monthLabel(data.month)})`} extra={<Tag color="blue">Recharts</Tag>}>
                {data.monthly_series.some((m) => m.income || m.expense) ? (
                  <ResponsiveContainer width="100%" height={300}>
                    <BarChart data={data.monthly_series} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.25)" />
                      <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                      <YAxis tickFormatter={(v) => `${Math.round(Number(v) / 1_000_000)}tr`} tick={{ fontSize: 12 }} />
                      <ReTooltip formatter={(v: number, name: string) => [formatVND(Number(v)), name === "income" ? "Thu nhập" : "Chi tiêu"]} />
                      <Legend formatter={(v) => (v === "income" ? "Thu nhập" : "Chi tiêu")} />
                      <Bar dataKey="income" fill="#10b981" radius={[6, 6, 0, 0]} maxBarSize={42} />
                      <Bar dataKey="expense" fill="#ef4444" radius={[6, 6, 0, 0]} maxBarSize={42} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <Empty description="Chưa có dữ liệu thu chi" />
                )}
              </Card>
            </Col>
            <Col xs={24} lg={9}>
              <Card title="Chi tiêu theo danh mục">
                {data.by_category.length > 0 ? (
                  <>
                    <ResponsiveContainer width="100%" height={220}>
                      <PieChart>
                        <Pie
                          data={data.by_category}
                          dataKey="amount"
                          nameKey="name"
                          innerRadius={55}
                          outerRadius={85}
                          paddingAngle={2}
                        >
                          {data.by_category.map((c) => (
                            <Cell key={c.category_id} fill={c.color || "#94a3b8"} />
                          ))}
                        </Pie>
                        <ReTooltip formatter={(v: number, name: string) => [formatVND(Number(v)), name]} />
                      </PieChart>
                    </ResponsiveContainer>
                    <List
                      size="small"
                      dataSource={data.top_categories}
                      renderItem={(c) => (
                        <List.Item>
                          <Space>
                            <span style={{ width: 10, height: 10, borderRadius: 3, background: c.color, display: "inline-block" }} />
                            {c.name}
                          </Space>
                          <Space>
                            <Typography.Text strong>{formatVND(c.amount)}</Typography.Text>
                            <Typography.Text type="secondary">({c.percent}%)</Typography.Text>
                          </Space>
                        </List.Item>
                      )}
                    />
                  </>
                ) : (
                  <Empty description="Chưa có khoản chi nào trong tháng" />
                )}
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
            <Col xs={24} lg={14}>
              <Card
                title="Cảnh báo ngân sách"
                extra={<Button type="link" onClick={() => navigate("/budgets")}>Xem ngân sách</Button>}
              >
                {data.budgets.length === 0 ? (
                  <Empty description="Chưa thiết lập ngân sách tháng này">
                    <Button type="primary" onClick={() => navigate("/budgets")}>Thiết lập ngân sách</Button>
                  </Empty>
                ) : (
                  <Space direction="vertical" style={{ width: "100%" }} size={14}>
                    {data.budgets.map((b) => (
                      <div key={b.id}>
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                          <Space>
                            <span style={{ width: 10, height: 10, borderRadius: 3, background: b.category_color || "#6366f1", display: "inline-block" }} />
                            <Typography.Text strong>{b.category_name}</Typography.Text>
                            {b.warnings.length > 0 && (
                              <Tag color={b.status === "exceeded" ? "red" : b.status === "critical" ? "orange" : "gold"}>
                                {b.percent.toFixed(0)}%
                              </Tag>
                            )}
                          </Space>
                          <Typography.Text type="secondary">
                            {formatVND(b.spent)} / {formatVND(b.amount)}
                          </Typography.Text>
                        </div>
                        <Progress
                          percent={Math.min(b.percent, 100)}
                          showInfo={false}
                          strokeColor={b.status === "exceeded" ? "#ef4444" : b.status === "critical" ? "#f97316" : b.status === "warning" ? "#f59e0b" : "#6366f1"}
                        />
                        <Typography.Text type={b.remaining < 0 ? "danger" : "secondary"} style={{ fontSize: 12 }}>
                          {b.remaining < 0 ? `Vượt ${formatVND(Math.abs(b.remaining))}` : `Còn lại ${formatVND(b.remaining)}`}
                        </Typography.Text>
                      </div>
                    ))}
                  </Space>
                )}
              </Card>
            </Col>
            <Col xs={24} lg={10}>
              <Card
                title="Giao dịch gần đây"
                extra={<Button type="link" onClick={() => navigate("/transactions")}>Tất cả</Button>}
              >
                {data.recent_transactions.length === 0 ? (
                  <Empty description="Chưa có giao dịch" />
                ) : (
                  <List
                    size="small"
                    dataSource={data.recent_transactions}
                    renderItem={(t) => (
                      <List.Item>
                        <Space>
                          <span
                            style={{
                              width: 32,
                              height: 32,
                              borderRadius: 8,
                              display: "inline-flex",
                              alignItems: "center",
                              justifyContent: "center",
                              background: t.type === "income" ? "rgba(16,185,129,0.12)" : "rgba(239,68,68,0.12)",
                              color: t.type === "income" ? "#10b981" : "#ef4444",
                            }}
                          >
                            {t.type === "income" ? <ArrowUpOutlined /> : <ArrowDownOutlined />}
                          </span>
                          <div>
                            <div style={{ fontWeight: 500 }}>{t.name}</div>
                            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                              {t.category_name} · {dayjs(t.transaction_date).format("DD/MM/YYYY")}
                              {t.source === "ocr" && " · OCR"}
                            </Typography.Text>
                          </div>
                        </Space>
                        <Typography.Text strong style={{ color: t.type === "income" ? "#10b981" : "#ef4444" }}>
                          {t.type === "income" ? "+" : "−"}
                          {formatVND(t.amount)}
                        </Typography.Text>
                      </List.Item>
                    )}
                  />
                )}
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
            <Col xs={24} lg={14}>
              <Card
                title={
                  <Space>
                    <WalletOutlined /> Ví của tôi
                  </Space>
                }
                extra={<Button type="link" onClick={() => navigate("/wallets")}>Quản lý ví</Button>}
              >
                {(data.wallets || []).length === 0 ? (
                  <Empty description="Chưa có ví nào">
                    <Button type="primary" onClick={() => navigate("/wallets")}>Tạo ví</Button>
                  </Empty>
                ) : (
                  <>
                    <Row gutter={[12, 12]} style={{ marginBottom: 8 }}>
                      <Col xs={12} sm={8}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>Tổng tài sản</Typography.Text>
                        <div>
                          <Typography.Text strong style={{ fontSize: 22 }}>
                            {formatVND(data.total_assets ?? (data.wallets || []).filter((w) => w.is_active).reduce((s, w) => s + w.balance, 0))}
                          </Typography.Text>
                        </div>
                      </Col>
                      <Col xs={12} sm={16}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>Số ví đang hoạt động</Typography.Text>
                        <div><Typography.Text strong style={{ fontSize: 22 }}>{data.wallet_count ?? (data.wallets || []).filter((w) => w.is_active).length}</Typography.Text></div>
                      </Col>
                    </Row>
                    <Row gutter={[10, 10]}>
                      {(data.wallets || []).filter((w) => w.is_active).map((w) => (
                        <Col xs={12} md={8} key={w.id}>
                          <div
                            style={{
                              padding: "10px 12px",
                              borderRadius: 10,
                              border: "1px solid rgba(148,163,184,0.25)",
                              cursor: "pointer",
                            }}
                            onClick={() => navigate("/wallets")}
                          >
                            <Typography.Text type="secondary" style={{ fontSize: 12 }}>{w.name}</Typography.Text>
                            <div>
                              <Typography.Text strong style={{ color: w.balance < 0 ? "#ef4444" : undefined }}>
                                {formatVND(w.balance)}
                              </Typography.Text>
                            </div>
                          </div>
                        </Col>
                      ))}
                    </Row>
                  </>
                )}
              </Card>
            </Col>
            <Col xs={24} lg={10}>
              <Card
                title={
                  <Space>
                    <RobotOutlined /> Trợ lý AI
                  </Space>
                }
                extra={<Button type="link" onClick={() => navigate("/chat")}>Mở trợ lý</Button>}
              >
                <Typography.Paragraph type="secondary" style={{ marginBottom: 10 }}>
                  Hỏi về số dư, chi tiêu, ngân sách hoặc yêu cầu tạo giao dịch — AI sẽ xem trước và chỉ thực hiện sau khi bạn xác nhận.
                </Typography.Paragraph>
                <Space.Compact style={{ width: "100%" }}>
                  <Input
                    value={askText}
                    onChange={(e) => setAskText(e.target.value)}
                    onPressEnter={askAI}
                    placeholder="VD: Tháng này tôi chi tiêu thế nào?"
                  />
                  <Button type="primary" icon={<SendOutlined />} onClick={askAI}>Hỏi</Button>
                </Space.Compact>
                <Space wrap style={{ marginTop: 10 }}>
                  {["Tháng này tôi chi tiêu thế nào?", "Ngân sách ăn uống còn bao nhiêu?", "Số dư các ví của tôi?"].map((q) => (
                    <Button key={q} size="small" onClick={() => navigate(`/chat?q=${encodeURIComponent(q)}`)}>
                      {q}
                    </Button>
                  ))}
                </Space>
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
            <Col xs={24} lg={14}>
              <Card
                title="Tiến độ quỹ tiết kiệm"
                extra={<Button type="link" onClick={() => navigate("/savings-goals")}>Xem tất cả</Button>}
              >
                {(data.savings_goals || []).length === 0 ? (
                  <Empty description="Chưa có mục tiêu tiết kiệm">
                    <Button type="primary" onClick={() => navigate("/savings-goals")}>Tạo mục tiêu</Button>
                  </Empty>
                ) : (
                  <Space direction="vertical" style={{ width: "100%" }} size={14}>
                    {(data.savings_goals || []).map((g) => (
                      <div key={g.id}>
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                          <Typography.Text strong>{g.name}</Typography.Text>
                          <Typography.Text type="secondary">
                            {formatVND(g.current_amount)} / {formatVND(g.target_amount)}
                          </Typography.Text>
                        </div>
                        <Progress percent={Math.round(g.progress_percent)} strokeColor={g.progress_percent >= 100 ? "#10b981" : "#6366f1"} />
                      </div>
                    ))}
                  </Space>
                )}
              </Card>
            </Col>
            <Col xs={24} lg={10}>
              <Card
                title="Ngân sách ăn uống tháng này"
                extra={<Button type="link" onClick={() => navigate("/wallets")}>Ngân sách</Button>}
              >
                {data.food_budget && data.food_budget.has_budget ? (
                  <>
                    <Row gutter={[12, 12]}>
                      <Col span={12}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>Hạn mức</Typography.Text>
                        <div><Typography.Text strong>{formatVND(data.food_budget.amount)}</Typography.Text></div>
                      </Col>
                      <Col span={12}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>Đã chi</Typography.Text>
                        <div><Typography.Text strong style={{ color: "#ef4444" }}>{formatVND(data.food_budget.spent)}</Typography.Text></div>
                      </Col>
                      <Col span={12}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>Còn lại</Typography.Text>
                        <div><Typography.Text strong style={{ color: data.food_budget.remaining < 0 ? "#ef4444" : "#10b981" }}>{formatVND(data.food_budget.remaining)}</Typography.Text></div>
                      </Col>
                      <Col span={12}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>Còn {data.food_budget.days_left} ngày</Typography.Text>
                        <div><Typography.Text strong>{formatVND(data.food_budget.remaining_per_day)}/ngày</Typography.Text></div>
                      </Col>
                    </Row>
                    <Button block style={{ marginTop: 12 }} icon={<BulbOutlined />} onClick={() => navigate("/meal-plans")}>
                      Lập thực đơn theo ngân sách còn lại
                    </Button>
                  </>
                ) : (
                  <Empty description="Chưa thiết lập ngân sách danh mục Ăn uống">
                    <Button type="primary" onClick={() => navigate("/wallets")}>Thiết lập ngân sách</Button>
                  </Empty>
                )}
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
            <Col xs={24} lg={14}>
              <Card title="Top danh mục chi tiêu">
                {data.top_categories.length === 0 ? (
                  <Empty description="Chưa có dữ liệu" />
                ) : (
                  <Table
                    rowKey="category_id"
                    size="small"
                    pagination={false}
                    dataSource={data.top_categories}
                    columns={[
                      {
                        title: "Danh mục",
                        dataIndex: "name",
                        render: (name: string, row) => (
                          <Space>
                            <span style={{ width: 10, height: 10, borderRadius: 3, background: row.color, display: "inline-block" }} />
                            {name}
                          </Space>
                        ),
                      },
                      { title: "Số tiền", dataIndex: "amount", align: "right", render: (v: number) => formatVND(v) },
                      { title: "Tỷ trọng", dataIndex: "percent", align: "right", render: (v: number) => `${v}%` },
                    ]}
                  />
                )}
              </Card>
            </Col>
            <Col xs={24} lg={10}>
              <Card
                title="Cảnh báo chi tiêu"
                extra={<Button type="link" onClick={() => navigate("/alerts")}>Xem tất cả ({data.unread_alerts} chưa đọc)</Button>}
              >
                {(data.budget_alerts || []).length === 0 ? (
                  <Empty description="Không có cảnh báo ngân sách" />
                ) : (
                  <List
                    size="small"
                    dataSource={(data.budget_alerts || []).slice(0, 4)}
                    renderItem={(b) => (
                      <List.Item>
                        <Space>
                          <AlertOutlined style={{ color: b.status === "exceeded" ? "#ef4444" : "#f59e0b" }} />
                          <div>
                            <div style={{ fontWeight: 500 }}>{b.category_name}</div>
                            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                              Đã dùng {b.percent.toFixed(0)}% — {b.remaining < 0 ? `vượt ${formatVND(Math.abs(b.remaining))}` : `còn ${formatVND(b.remaining)}`}
                            </Typography.Text>
                          </div>
                        </Space>
                      </List.Item>
                    )}
                  />
                )}
              </Card>
            </Col>
          </Row>
        </>
      ) : null}
    </div>
  );
}
