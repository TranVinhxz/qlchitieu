import { useMemo, useState } from "react";
import { DownloadOutlined } from "@ant-design/icons";
import { Alert, App, Button, Card, Col, DatePicker, Empty, Row, Space, Statistic, Table, Typography } from "antd";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as ReTooltip,
  XAxis,
  YAxis,
} from "recharts";
import dayjs, { type Dayjs } from "dayjs";
import { PageHeader } from "@/layouts/MainLayout";
import { reportApi } from "@/services/api";
import { useApi } from "@/hooks/useApi";
import { formatVND, monthLabel } from "@/utils/format";
import type { ReportOverview } from "@/types";

const { RangePicker } = DatePicker;

export default function ReportsPage() {
  const { message } = App.useApp();
  const [range, setRange] = useState<[Dayjs, Dayjs]>([dayjs().startOf("month"), dayjs().endOf("month")]);
  const start = range[0].format("YYYY-MM-DD");
  const end = range[1].format("YYYY-MM-DD");
  const { data, loading, error } = useApi<ReportOverview>(
    () => reportApi.overview(start, end).then((r) => r.data),
    [start, end]
  );

  const pieData = useMemo(() => (data?.by_category || []).slice(0, 8), [data]);

  const exportCsv = () => {
    if (!data) return;
    const rows = [
      ["Danh mục", "Số tiền", "Tỷ trọng (%)"],
      ...data.by_category.map((c) => [c.name, String(c.amount), String(c.percent)]),
      [],
      ["Tổng thu", String(data.total_income)],
      ["Tổng chi", String(data.total_expense)],
      ["Số dư", String(data.balance)],
      ["Tỷ lệ tiết kiệm (%)", String(data.savings_rate)],
    ];
    const csv = "\uFEFF" + rows.map((r) => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `bao-cao-${start}-den-${end}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    message.success("Đã xuất báo cáo CSV");
  };

  return (
    <div>
      <PageHeader
        title="Báo cáo thống kê"
        subtitle="Phân tích thu chi theo thời gian, danh mục và xu hướng"
        extra={
          <Space wrap>
            <RangePicker
              value={range}
              onChange={(v) => v && v[0] && v[1] && setRange([v[0], v[1]])}
              format="DD/MM/YYYY"
              allowClear={false}
            />
            <Button icon={<DownloadOutlined />} onClick={exportCsv} disabled={!data}>
              Xuất CSV
            </Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />}

      <Row gutter={[16, 16]}>
        <Col xs={12} lg={6}>
          <Card size="small">
            <Statistic title="Tổng thu nhập" value={data?.total_income ?? 0} formatter={(v) => formatVND(Number(v))} valueStyle={{ color: "#10b981" }} />
          </Card>
        </Col>
        <Col xs={12} lg={6}>
          <Card size="small">
            <Statistic title="Tổng chi tiêu" value={data?.total_expense ?? 0} formatter={(v) => formatVND(Number(v))} valueStyle={{ color: "#ef4444" }} />
          </Card>
        </Col>
        <Col xs={12} lg={6}>
          <Card size="small">
            <Statistic title="Số dư" value={data?.balance ?? 0} formatter={(v) => formatVND(Number(v))} valueStyle={{ color: "#6366f1" }} />
          </Card>
        </Col>
        <Col xs={12} lg={6}>
          <Card size="small">
            <Statistic title="Tỷ lệ tiết kiệm" value={data?.savings_rate ?? 0} suffix="%" precision={1} valueStyle={{ color: "#f59e0b" }} />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={14}>
          <Card title="Thu chi theo tháng" loading={loading}>
            {data?.monthly?.length ? (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={data.monthly}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.25)" />
                  <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                  <YAxis tickFormatter={(v) => `${Math.round(Number(v) / 1_000_000)}tr`} tick={{ fontSize: 12 }} />
                  <ReTooltip formatter={(v: number, n: string) => [formatVND(Number(v)), n === "income" ? "Thu nhập" : "Chi tiêu"]} />
                  <Legend formatter={(v) => (v === "income" ? "Thu nhập" : "Chi tiêu")} />
                  <Bar dataKey="income" fill="#10b981" radius={[6, 6, 0, 0]} maxBarSize={40} />
                  <Bar dataKey="expense" fill="#ef4444" radius={[6, 6, 0, 0]} maxBarSize={40} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Empty description="Chưa có dữ liệu" />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="Chi tiêu theo danh mục" loading={loading}>
            {pieData.length ? (
              <>
                <ResponsiveContainer width="100%" height={230}>
                  <PieChart>
                    <Pie data={pieData} dataKey="amount" nameKey="name" innerRadius={55} outerRadius={88} paddingAngle={2}>
                      {pieData.map((c) => (
                        <Cell key={c.category_id} fill={c.color || "#94a3b8"} />
                      ))}
                    </Pie>
                    <ReTooltip formatter={(v: number, n: string) => [formatVND(Number(v)), n]} />
                  </PieChart>
                </ResponsiveContainer>
                <Table
                  rowKey="category_id"
                  size="small"
                  pagination={false}
                  dataSource={pieData}
                  columns={[
                    { title: "Danh mục", dataIndex: "name" },
                    { title: "Số tiền", dataIndex: "amount", align: "right", render: (v: number) => formatVND(v) },
                    { title: "%", dataIndex: "percent", align: "right", render: (v: number) => `${v}%` },
                  ]}
                />
              </>
            ) : (
              <Empty description="Chưa có khoản chi nào" />
            )}
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={14}>
          <Card title="Xu hướng chi tiêu theo ngày" loading={loading}>
            {data?.daily?.length ? (
              <ResponsiveContainer width="100%" height={280}>
                <AreaChart data={data.daily}>
                  <defs>
                    <linearGradient id="expGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#ef4444" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="incGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.25)" />
                  <XAxis dataKey="date" tickFormatter={(v) => dayjs(v).format("DD/MM")} tick={{ fontSize: 11 }} />
                  <YAxis tickFormatter={(v) => `${Math.round(Number(v) / 1_000)}k`} tick={{ fontSize: 11 }} />
                  <ReTooltip labelFormatter={(v) => dayjs(v).format("DD/MM/YYYY")} formatter={(v: number, n: string) => [formatVND(Number(v)), n === "income" ? "Thu nhập" : "Chi tiêu"]} />
                  <Legend formatter={(v) => (v === "income" ? "Thu nhập" : "Chi tiêu")} />
                  <Area type="monotone" dataKey="expense" stroke="#ef4444" fill="url(#expGrad)" strokeWidth={2} />
                  <Area type="monotone" dataKey="income" stroke="#10b981" fill="url(#incGrad)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <Empty description="Chưa có dữ liệu trong khoảng này" />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="Top khoản chi lớn nhất" loading={loading}>
            {data?.top_expenses?.length ? (
              <Table
                rowKey="id"
                size="small"
                pagination={false}
                dataSource={data.top_expenses}
                columns={[
                  { title: "Tên", dataIndex: "name", ellipsis: true },
                  { title: "Danh mục", dataIndex: "category_name", width: 110 },
                  { title: "Số tiền", dataIndex: "amount", align: "right", render: (v: number) => formatVND(v) },
                ]}
              />
            ) : (
              <Empty description="Chưa có khoản chi" />
            )}
          </Card>
        </Col>
      </Row>

      <Card style={{ marginTop: 16 }} title="Diễn biến số dư theo tháng">
        {data?.monthly?.length ? (
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={data.monthly.map((m) => ({ ...m, balance: m.income - m.expense }))}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.25)" />
              <XAxis dataKey="month" tick={{ fontSize: 12 }} />
              <YAxis tickFormatter={(v) => `${Math.round(Number(v) / 1_000_000)}tr`} tick={{ fontSize: 12 }} />
              <ReTooltip formatter={(v: number) => [formatVND(Number(v)), "Số dư"]} />
              <Line type="monotone" dataKey="balance" stroke="#6366f1" strokeWidth={2.5} dot={{ r: 4 }} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <Empty description="Chưa có dữ liệu" />
        )}
      </Card>

      <Typography.Paragraph type="secondary" style={{ marginTop: 12, fontSize: 12 }}>
        Báo cáo được tổng hợp trực tiếp từ cơ sở dữ liệu qua API /api/reports/overview. Khoảng thời gian đang xem: {start} → {end} ({monthLabel(start.slice(0, 7))}).
      </Typography.Paragraph>
    </div>
  );
}
