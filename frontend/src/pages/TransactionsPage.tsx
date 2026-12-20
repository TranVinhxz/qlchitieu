import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  DeleteOutlined,
  EditOutlined,
  FilterOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
  SwapOutlined,
} from "@ant-design/icons";
import {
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
  Row,
  Segmented,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs, { type Dayjs } from "dayjs";
import { PageHeader } from "@/layouts/MainLayout";
import { categoryApi, transactionApi, walletApi, type TransactionQuery } from "@/services/api";
import { errorMessage } from "@/services/http";
import { formatVND, todayISO } from "@/utils/format";
import type { Category, Transaction, TransactionList, Wallet } from "@/types";

interface FilterState {
  search: string;
  type?: "income" | "expense";
  category_id?: string;
  wallet_id?: string;
  range?: [Dayjs, Dayjs];
  min_amount?: number;
  max_amount?: number;
  sort: NonNullable<TransactionQuery["sort"]>;
}

export default function TransactionsPage() {
  const { message } = App.useApp();
  const [searchParams, setSearchParams] = useSearchParams();
  const [filters, setFilters] = useState<FilterState>({ search: "", sort: "date_desc" });
  const [applied, setApplied] = useState<FilterState>(filters);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [data, setData] = useState<TransactionList | null>(null);
  const [loading, setLoading] = useState(false);
  const [categories, setCategories] = useState<Category[]>([]);
  const [wallets, setWallets] = useState<Wallet[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Transaction | null>(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  const loadCategories = async () => {
    const { data: cats } = await categoryApi.list();
    setCategories(cats);
  };

  const loadWallets = async () => {
    try {
      const { data: ws } = await walletApi.list(false);
      setWallets(ws);
    } catch {
      // bỏ qua
    }
  };

  const load = async () => {
    setLoading(true);
    try {
      const params: TransactionQuery = {
        search: applied.search || undefined,
        type: applied.type,
        category_id: applied.category_id,
        wallet_id: applied.wallet_id,
        start_date: applied.range?.[0]?.format("YYYY-MM-DD"),
        end_date: applied.range?.[1]?.format("YYYY-MM-DD"),
        min_amount: applied.min_amount,
        max_amount: applied.max_amount,
        sort: applied.sort,
        page,
        page_size: pageSize,
      };
      const { data: result } = await transactionApi.list(params);
      setData(result);
    } catch {
      // lỗi đã được interceptor hiển thị
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadCategories();
    void loadWallets();
  }, []);

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [applied, page, pageSize]);

  useEffect(() => {
    if (searchParams.get("new") === "1") {
      openCreate();
      setSearchParams({}, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      type: "expense",
      transaction_date: dayjs(),
      amount: undefined,
      name: "",
      note: "",
      wallet_id: wallets[0]?.id,
    });
    setModalOpen(true);
  };

  const openEdit = (txn: Transaction) => {
    setEditing(txn);
    form.setFieldsValue({
      name: txn.name,
      amount: txn.amount,
      type: txn.type,
      category_id: txn.category_id,
      wallet_id: txn.wallet_id || undefined,
      transaction_date: dayjs(txn.transaction_date),
      note: txn.note,
    });
    setModalOpen(true);
  };

  const submit = async () => {
    try {
      const values = await form.validateFields();
      setSaving(true);
      const payload = {
        name: values.name,
        amount: values.amount,
        type: values.type,
        category_id: values.category_id,
        wallet_id: values.wallet_id || null,
        transaction_date: (values.transaction_date as Dayjs).format("YYYY-MM-DD"),
        note: values.note || "",
      };
      if (editing) {
        await transactionApi.update(editing.id, payload);
        message.success("Đã cập nhật giao dịch");
      } else {
        await transactionApi.create(payload);
        message.success("Đã thêm giao dịch");
      }
      setModalOpen(false);
      await load();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được giao dịch"));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (txn: Transaction) => {
    try {
      await transactionApi.remove(txn.id);
      message.success("Đã xóa giao dịch");
      await load();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được giao dịch"));
    }
  };

  const typeValue = Form.useWatch("type", form);
  const formCategories = useMemo(
    () => categories.filter((c) => c.type === typeValue),
    [categories, typeValue]
  );

  const columns: ColumnsType<Transaction> = [
    {
      title: "Ngày",
      dataIndex: "transaction_date",
      width: 110,
      render: (v: string) => dayjs(v).format("DD/MM/YYYY"),
    },
    {
      title: "Tên giao dịch",
      dataIndex: "name",
      render: (name: string, row) => (
        <div>
          <div style={{ fontWeight: 500 }}>{name}</div>
          {row.note && (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {row.note}
            </Typography.Text>
          )}
        </div>
      ),
    },
    {
      title: "Danh mục",
      dataIndex: "category_name",
      width: 140,
      render: (v: string, row) => {
        const cat = categories.find((c) => c.id === row.category_id);
        return <Tag color={cat?.color || "default"} style={{ color: "#fff", border: "none" }}>{v || "Khác"}</Tag>;
      },
    },
    {
      title: "Loại",
      dataIndex: "type",
      width: 100,
      render: (v: string) => (v === "income" ? <Tag color="green">Thu</Tag> : <Tag color="red">Chi</Tag>),
    },
    {
      title: "Số tiền",
      dataIndex: "amount",
      align: "right",
      width: 140,
      render: (v: number, row) => (
        <Typography.Text strong style={{ color: row.type === "income" ? "#10b981" : "#ef4444" }}>
          {row.type === "income" ? "+" : "−"}
          {formatVND(v)}
        </Typography.Text>
      ),
    },
    {
      title: "Ví",
      dataIndex: "wallet_name",
      width: 130,
      render: (v: string | null | undefined) => (v ? <Tag color="cyan">{v}</Tag> : <Typography.Text type="secondary">—</Typography.Text>),
    },
    {
      title: "Nguồn",
      dataIndex: "source",
      width: 100,
      render: (v: string) =>
        v === "ocr" ? <Tag color="purple">OCR</Tag> : v === "ai" ? <Tag color="geekblue">Trợ lý AI</Tag> : v === "recurring" ? <Tag>Định kỳ</Tag> : <Tag>Nhập tay</Tag>,
    },
    {
      title: "",
      key: "actions",
      width: 100,
      render: (_, row) => (
        <Space size={4}>
          <Button size="small" type="text" icon={<EditOutlined />} onClick={() => openEdit(row)} aria-label="Sửa" />
          <Popconfirm title="Xóa giao dịch này?" description="Hành động này không thể hoàn tác." onConfirm={() => remove(row)} okText="Xóa" cancelText="Hủy">
            <Button size="small" type="text" danger icon={<DeleteOutlined />} aria-label="Xóa" />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const applyFilters = () => {
    setPage(1);
    setApplied(filters);
  };

  const clearFilters = () => {
    const fresh: FilterState = { search: "", sort: "date_desc" };
    setFilters(fresh);
    setApplied(fresh);
    setPage(1);
  };

  return (
    <div>
      <PageHeader
        title="Quản lý giao dịch"
        subtitle="Thêm, sửa, xóa và tìm kiếm khoản thu chi"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
            Thêm giao dịch
          </Button>
        }
      />

      <Card style={{ marginBottom: 16 }}>
        <Row gutter={[12, 12]} align="bottom">
          <Col xs={24} md={6}>
            <Input
              allowClear
              prefix={<SearchOutlined />}
              placeholder="Tìm theo tên hoặc ghi chú"
              value={filters.search}
              onChange={(e) => setFilters({ ...filters, search: e.target.value })}
              onPressEnter={applyFilters}
            />
          </Col>
          <Col xs={12} md={3}>
            <Select
              style={{ width: "100%" }}
              placeholder="Loại"
              allowClear
              value={filters.type}
              onChange={(v) => setFilters({ ...filters, type: v })}
              options={[
                { value: "income", label: "Thu nhập" },
                { value: "expense", label: "Chi tiêu" },
              ]}
            />
          </Col>
          <Col xs={12} md={3}>
            <Select
              style={{ width: "100%" }}
              placeholder="Ví"
              allowClear
              value={filters.wallet_id}
              onChange={(v) => setFilters({ ...filters, wallet_id: v })}
              options={wallets.map((w) => ({ value: w.id, label: w.name }))}
            />
          </Col>
          <Col xs={12} md={4}>
            <Select
              style={{ width: "100%" }}
              placeholder="Danh mục"
              allowClear
              value={filters.category_id}
              onChange={(v) => setFilters({ ...filters, category_id: v })}
              options={categories
                .filter((c) => !filters.type || c.type === filters.type)
                .map((c) => ({ value: c.id, label: c.name }))}
            />
          </Col>
          <Col xs={24} md={5}>
            <DatePicker.RangePicker
              style={{ width: "100%" }}
              value={filters.range}
              onChange={(v) => setFilters({ ...filters, range: (v as [Dayjs, Dayjs]) || undefined })}
              format="DD/MM/YYYY"
              placeholder={["Từ ngày", "Đến ngày"]}
            />
          </Col>
          <Col xs={12} md={4}>
            <Space style={{ width: "100%" }}>
              <Button type="primary" icon={<FilterOutlined />} onClick={applyFilters} block>
                Lọc
              </Button>
              <Button icon={<ReloadOutlined />} onClick={clearFilters} aria-label="Xóa bộ lọc" />
            </Space>
          </Col>
        </Row>
        <Row gutter={[12, 12]} style={{ marginTop: 12 }}>
          <Col xs={12} md={4}>
            <InputNumber
              style={{ width: "100%" }}
              placeholder="Số tiền từ"
              min={0}
              value={filters.min_amount}
              onChange={(v) => setFilters({ ...filters, min_amount: v ?? undefined })}
              formatter={(v) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : "")}
              parser={(v) => Number((v || "").replace(/\./g, "")) as unknown as never}
            />
          </Col>
          <Col xs={12} md={4}>
            <InputNumber
              style={{ width: "100%" }}
              placeholder="Số tiền đến"
              min={0}
              value={filters.max_amount}
              onChange={(v) => setFilters({ ...filters, max_amount: v ?? undefined })}
              formatter={(v) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : "")}
              parser={(v) => Number((v || "").replace(/\./g, "")) as unknown as never}
            />
          </Col>
          <Col xs={24} md={8}>
            <Segmented
              value={filters.sort}
              onChange={(v) => setFilters({ ...filters, sort: v as FilterState["sort"] })}
              options={[
                { value: "date_desc", label: "Mới nhất" },
                { value: "date_asc", label: "Cũ nhất" },
                { value: "amount_desc", label: "Tiền giảm" },
                { value: "amount_asc", label: "Tiền tăng" },
              ]}
            />
          </Col>
        </Row>
      </Card>

      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col xs={12} md={6}>
          <Card size="small">
            <Statistic title="Tổng thu (theo bộ lọc)" value={data?.total_income ?? 0} formatter={(v) => formatVND(Number(v))} valueStyle={{ color: "#10b981", fontSize: 20 }} />
          </Card>
        </Col>
        <Col xs={12} md={6}>
          <Card size="small">
            <Statistic title="Tổng chi (theo bộ lọc)" value={data?.total_expense ?? 0} formatter={(v) => formatVND(Number(v))} valueStyle={{ color: "#ef4444", fontSize: 20 }} />
          </Card>
        </Col>
        <Col xs={24} md={12}>
          <Card size="small">
            <Statistic title="Số giao dịch" value={data?.total ?? 0} suffix="giao dịch" />
          </Card>
        </Col>
      </Row>

      <Card>
        <Table
          rowKey="id"
          loading={loading}
          dataSource={data?.items || []}
          columns={columns}
          scroll={{ x: 860 }}
          locale={{ emptyText: <Empty description="Không có giao dịch phù hợp. Hãy thêm giao dịch hoặc xóa bộ lọc." /> }}
          pagination={{
            current: page,
            pageSize,
            total: data?.total ?? 0,
            showSizeChanger: true,
            showTotal: (total) => `Tổng ${total} giao dịch`,
            onChange: (p, ps) => {
              setPage(p);
              setPageSize(ps);
            },
          }}
        />
      </Card>

      <Modal
        title={editing ? "Sửa giao dịch" : "Thêm giao dịch"}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={submit}
        confirmLoading={saving}
        okText={editing ? "Cập nhật" : "Thêm"}
        cancelText="Hủy"
        destroyOnClose
        width={520}
      >
        <Form form={form} layout="vertical" requiredMark={false} preserve={false}>
          <Form.Item name="type" label="Loại giao dịch" rules={[{ required: true }]}>
            <Segmented
              block
              options={[
                { value: "expense", label: "Chi tiêu" },
                { value: "income", label: "Thu nhập" },
              ]}
              onChange={() => form.setFieldValue("category_id", undefined)}
            />
          </Form.Item>
          <Form.Item name="name" label="Tên giao dịch" rules={[{ required: true, message: "Vui lòng nhập tên giao dịch" }, { max: 200 }]}>
            <Input placeholder="VD: Cơm trưa, Lương tháng..." />
          </Form.Item>
          <Row gutter={12}>
            <Col xs={24} sm={12}>
              <Form.Item name="amount" label="Số tiền (VNĐ)" rules={[{ required: true, message: "Vui lòng nhập số tiền" }]}>
                <InputNumber
                  style={{ width: "100%" }}
                  min={1}
                  max={1e13}
                  step={1000}
                  placeholder="0"
                  formatter={(v) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : "")}
                  parser={(v) => Number((v || "").replace(/\./g, "")) as unknown as never}
                />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="transaction_date" label="Ngày giao dịch" rules={[{ required: true, message: "Chọn ngày" }]}>
                <DatePicker style={{ width: "100%" }} format="DD/MM/YYYY" disabledDate={(d) => d.isAfter(dayjs().endOf("day"))} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="category_id" label="Danh mục" rules={[{ required: true, message: "Chọn danh mục" }]}>
            <Select
              placeholder="Chọn danh mục"
              options={formCategories.map((c) => ({ value: c.id, label: c.name }))}
              notFoundContent="Chưa có danh mục — hãy tạo trong Cài đặt"
            />
          </Form.Item>
          <Form.Item name="wallet_id" label="Ví" tooltip="Giao dịch sẽ được tính vào số dư của ví này">
            <Select
              placeholder="Ví mặc định"
              allowClear
              options={wallets.map((w) => ({ value: w.id, label: `${w.name} — ${formatVND(w.balance)}` }))}
              notFoundContent="Chưa có ví — hãy tạo trong Ví & Ngân sách"
            />
          </Form.Item>
          <Form.Item name="note" label="Ghi chú" rules={[{ max: 1000 }]}>
            <Input.TextArea rows={2} placeholder="Không bắt buộc" maxLength={1000} showCount />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
