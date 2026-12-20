import { useEffect, useState } from "react";
import {
  DeleteOutlined,
  InboxOutlined,
  PlusOutlined,
  ReloadOutlined,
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
  Row,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Typography,
  Upload,
} from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { PageHeader } from "@/layouts/MainLayout";
import { categoryApi, receiptApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { formatDate, formatDateTime, formatVND, todayISO } from "@/utils/format";
import type { Category, Receipt } from "@/types";

interface EditableItem {
  key: string;
  name: string;
  quantity: number;
  unit: string;
  unit_price: number;
  total_price: number;
}

const STATUS_TAG: Record<string, { color: string; label: string }> = {
  pending: { color: "gold", label: "Chờ xác nhận" },
  confirmed: { color: "green", label: "Đã xác nhận" },
  discarded: { color: "default", label: "Đã hủy" },
};

export default function ReceiptsPage() {
  const { message } = App.useApp();
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [scanning, setScanning] = useState(false);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState<Receipt | null>(null);
  const [items, setItems] = useState<EditableItem[]>([]);
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);
  const [form] = Form.useForm();

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await receiptApi.list();
      setReceipts(data);
    } catch {
      // bỏ qua
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    categoryApi.list("expense").then((r) => setCategories(r.data)).catch(() => undefined);
  }, []);

  const openEditor = (r: Receipt) => {
    setEditing(r);
    setItems(
      r.items.map((i, idx) => ({
        key: `${i.id}-${idx}`,
        name: i.name,
        quantity: i.quantity,
        unit: i.unit,
        unit_price: i.unit_price,
        total_price: i.total_price,
      }))
    );
    form.setFieldsValue({
      store_name: r.store_name || "",
      purchase_date: r.purchase_date ? dayjs(r.purchase_date) : dayjs(),
      total_amount: r.total_amount ?? 0,
      category_id: categories[0]?.id,
      note: "",
    });
  };

  const upload = async (file: File) => {
    setScanning(true);
    try {
      const { data } = await receiptApi.scan(file);
      message.success(
        data.receipt.status === "pending"
          ? `Đã quét hóa đơn bằng ${data.receipt.ocr_engine.toUpperCase()} — vui lòng kiểm tra và xác nhận`
          : "Đã quét hóa đơn"
      );
      if (data.duplicate) message.warning("Cảnh báo: ảnh hóa đơn này trùng với hóa đơn đã tải trước đó");
      await load();
      openEditor(data.receipt);
    } catch (e) {
      message.error(errorMessage(e, "Không quét được hóa đơn"));
    } finally {
      setScanning(false);
    }
    return false;
  };

  const recalcItem = (idx: number, patch: Partial<EditableItem>) => {
    setItems((prev) => {
      const next = [...prev];
      const merged = { ...next[idx], ...patch };
      if (patch.quantity !== undefined || patch.unit_price !== undefined) {
        merged.total_price = Math.round((merged.quantity || 0) * (merged.unit_price || 0) * 100) / 100;
      }
      next[idx] = merged;
      return next;
    });
  };

  const addItem = () => {
    setItems((prev) => [
      ...prev,
      { key: `new-${Date.now()}`, name: "", quantity: 1, unit: "", unit_price: 0, total_price: 0 },
    ]);
  };

  const saveEdits = async (): Promise<Receipt | null> => {
    if (!editing) return null;
    try {
      const values = await form.validateFields();
      if (items.length === 0) {
        message.error("Hóa đơn cần ít nhất 1 sản phẩm");
        return null;
      }
      const cleanItems = items.map((i) => ({
        name: i.name.trim(),
        quantity: i.quantity,
        unit: i.unit || "",
        unit_price: i.unit_price,
        total_price: i.total_price,
      }));
      if (cleanItems.some((i) => !i.name)) {
        message.error("Vui lòng nhập tên cho tất cả sản phẩm");
        return null;
      }
      const { data } = await receiptApi.update(editing.id, {
        store_name: values.store_name,
        purchase_date: (values.purchase_date as Dayjs).format("YYYY-MM-DD"),
        total_amount: values.total_amount,
        items: cleanItems,
      });
      setEditing(data);
      await load();
      return data;
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return null;
      message.error(errorMessage(e, "Không lưu được hóa đơn"));
      return null;
    }
  };

  const confirmReceipt = async () => {
    if (!editing) return;
    setConfirming(true);
    try {
      const saved = await saveEdits();
      if (!saved) return;
      const values = form.getFieldsValue();
      if (!values.category_id) {
        message.error("Chọn danh mục chi tiêu");
        return;
      }
      const sum = items.reduce((s, i) => s + i.total_price, 0);
      if (Math.abs(sum - values.total_amount) > 1) {
        Modal.confirm({
          title: "Tổng tiền không khớp",
          content: `Tổng hóa đơn (${formatVND(values.total_amount)}) khác tổng các dòng (${formatVND(sum)}). Bạn vẫn muốn xác nhận?`,
          okText: "Vẫn xác nhận",
          cancelText: "Kiểm tra lại",
          onOk: async () => {
            await doConfirm(values, saved);
          },
        });
        return;
      }
      await doConfirm(values, saved);
    } catch (e) {
      message.error(errorMessage(e, "Không xác nhận được hóa đơn"));
    } finally {
      setConfirming(false);
    }
  };

  const doConfirm = async (values: Record<string, unknown>, saved: Receipt) => {
    setConfirming(true);
    try {
      await receiptApi.confirm(saved.id, {
        store_name: String(values.store_name),
        purchase_date: (values.purchase_date as Dayjs).format("YYYY-MM-DD"),
        category_id: String(values.category_id),
        total_amount: Number(values.total_amount),
        items: items.map((i) => ({
          name: i.name,
          quantity: i.quantity,
          unit: i.unit,
          unit_price: i.unit_price,
          total_price: i.total_price,
        })),
        note: String(values.note || ""),
      });
      message.success("Đã xác nhận hóa đơn và tạo giao dịch chi tiêu");
      setEditing(null);
      await load();
    } catch (e) {
      message.error(errorMessage(e, "Không xác nhận được hóa đơn"));
    } finally {
      setConfirming(false);
    }
  };

  const discard = async (r: Receipt) => {
    try {
      await receiptApi.discard(r.id);
      message.success("Đã hủy hóa đơn");
      if (editing?.id === r.id) setEditing(null);
      await load();
    } catch (e) {
      message.error(errorMessage(e, "Không hủy được hóa đơn"));
    }
  };

  const totalItems = items.reduce((s, i) => s + (i.total_price || 0), 0);

  return (
    <div>
      <PageHeader
        title="Quét hóa đơn bằng OCR"
        subtitle="Tải ảnh hóa đơn → OpenCV tiền xử lý → PaddleOCR → Qwen trích xuất → bạn kiểm tra & xác nhận"
        extra={
          <Space wrap>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>Tải lại</Button>
            <Upload accept="image/jpeg,image/png,image/webp,image/bmp" showUploadList={false} beforeUpload={upload}>
              <Button type="primary" icon={<InboxOutlined />} loading={scanning}>
                {scanning ? "Đang quét hóa đơn..." : "Tải ảnh hóa đơn"}
              </Button>
            </Upload>
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="Giao dịch chỉ được lưu sau khi bạn bấm 'Xác nhận'."
        description="Hệ thống kiểm tra tổng tiền, phát hiện ảnh mờ/nghiêng và cảnh báo hóa đơn trùng. Giá trị trích xuất có thể sai do chất lượng ảnh — hãy kiểm tra kỹ trước khi xác nhận."
      />

      <Card title="Hóa đơn đã tải lên" loading={loading}>
        {receipts.length === 0 ? (
          <Empty description="Chưa có hóa đơn nào. Hãy tải ảnh hóa đơn đầu tiên của bạn." />
        ) : (
          <Table
            rowKey="id"
            dataSource={receipts}
            pagination={{ pageSize: 8 }}
            scroll={{ x: 860 }}
            columns={[
              {
                title: "Cửa hàng",
                dataIndex: "store_name",
                render: (v: string, r) => (
                  <div>
                    <Typography.Text strong>{v || "(Chưa rõ)"}</Typography.Text>
                    <div style={{ fontSize: 12 }}>
                      <Typography.Text type="secondary">{formatDateTime(r.created_at)}</Typography.Text>
                    </div>
                  </div>
                ),
              },
              { title: "Ngày mua", dataIndex: "purchase_date", width: 110, render: (v: string | null) => formatDate(v) },
              {
                title: "Tổng tiền",
                dataIndex: "total_amount",
                width: 130,
                align: "right",
                render: (v: number | null) => (v !== null ? formatVND(v) : "—"),
              },
              { title: "Sản phẩm", width: 90, align: "center", render: (_, r) => r.items.length },
              {
                title: "Trạng thái",
                dataIndex: "status",
                width: 130,
                render: (v: string, r) => (
                  <Space direction="vertical" size={2}>
                    <Tag color={STATUS_TAG[v]?.color}>{STATUS_TAG[v]?.label || v}</Tag>
                    {r.warnings.length > 0 && <Tag color="orange">{r.warnings.length} cảnh báo</Tag>}
                  </Space>
                ),
              },
              {
                title: "OCR",
                dataIndex: "ocr_engine",
                width: 110,
                render: (v: string) => <Tag>{v ? v.toUpperCase() : "—"}</Tag>,
              },
              {
                title: "",
                key: "actions",
                width: 200,
                render: (_, r) => (
                  <Space size={2} wrap>
                    {r.status === "pending" && (
                      <Button size="small" type="link" onClick={() => openEditor(r)}>Kiểm tra & xác nhận</Button>
                    )}
                    {r.status === "confirmed" && (
                      <Button size="small" type="link" onClick={() => openEditor(r)}>Xem</Button>
                    )}
                    <Button size="small" type="link" onClick={() => setPreview(r.image_path)}>Ảnh</Button>
                    {r.status !== "confirmed" && (
                      <Popconfirm title="Hủy hóa đơn này?" onConfirm={() => discard(r)} okText="Hủy" cancelText="Không">
                        <Button size="small" type="link" danger>Hủy</Button>
                      </Popconfirm>
                    )}
                  </Space>
                ),
              },
            ]}
          />
        )}
      </Card>

      {/* Modal kiểm tra & xác nhận */}
      <Modal
        title={`Kiểm tra hóa đơn — ${editing?.ocr_engine?.toUpperCase() || ""}`}
        open={!!editing}
        onCancel={() => setEditing(null)}
        width={900}
        footer={
          <Space wrap>
            <Button onClick={() => setEditing(null)}>Đóng</Button>
            {editing?.status === "pending" && (
              <>
                <Button onClick={() => void saveEdits()} loading={saving}>Lưu nháp</Button>
                <Button type="primary" onClick={confirmReceipt} loading={confirming}>
                  Xác nhận & tạo giao dịch
                </Button>
              </>
            )}
          </Space>
        }
      >
        {editing && (
          <>
            {editing.warnings.length > 0 && (
              <Alert
                type="warning"
                showIcon
                style={{ marginBottom: 12 }}
                message="Cảnh báo từ quá trình OCR/kiểm tra"
                description={
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {editing.warnings.map((w, i) => <li key={i}>{w}</li>)}
                  </ul>
                }
              />
            )}
            <Row gutter={12}>
              <Col xs={24} md={10}>
                <div style={{ marginBottom: 8 }}>
                  <img
                    src={editing.image_path}
                    alt="Ảnh hóa đơn"
                    style={{ width: "100%", borderRadius: 10, border: "1px solid rgba(148,163,184,0.3)", cursor: "zoom-in" }}
                    onClick={() => setPreview(editing.image_path)}
                  />
                  <Button size="small" type="link" onClick={() => setPreview(editing.image_path)}>Xem ảnh lớn</Button>
                </div>
                <details>
                  <summary style={{ cursor: "pointer", fontSize: 13 }}>Văn bản OCR thô ({editing.raw_text.length} ký tự)</summary>
                  <pre style={{ maxHeight: 180, overflow: "auto", fontSize: 12, whiteSpace: "pre-wrap" }}>{editing.raw_text}</pre>
                </details>
              </Col>
              <Col xs={24} md={14}>
                <Form form={form} layout="vertical" requiredMark={false} disabled={editing.status !== "pending"}>
                  <Form.Item name="store_name" label="Tên cửa hàng" rules={[{ required: true, message: "Nhập tên cửa hàng" }]}>
                    <Input />
                  </Form.Item>
                  <Row gutter={12}>
                    <Col span={12}>
                      <Form.Item name="purchase_date" label="Ngày mua" rules={[{ required: true, message: "Chọn ngày mua" }]}>
                        <DatePicker style={{ width: "100%" }} format="DD/MM/YYYY" />
                      </Form.Item>
                    </Col>
                    <Col span={12}>
                      <Form.Item name="total_amount" label="Tổng hóa đơn (VNĐ)" rules={[{ required: true, message: "Nhập tổng tiền" }]}>
                        <InputNumber
                          style={{ width: "100%" }}
                          min={1}
                          formatter={(v) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : "")}
                          parser={(v) => Number((v || "").replace(/\./g, "")) as unknown as never}
                        />
                      </Form.Item>
                    </Col>
                  </Row>
                  {editing.status === "pending" && (
                    <>
                      <Form.Item name="category_id" label="Danh mục chi tiêu" rules={[{ required: true, message: "Chọn danh mục" }]}>
                        <Select
                          placeholder="Chọn danh mục"
                          options={categories.map((c) => ({ value: c.id, label: c.name }))}
                        />
                      </Form.Item>
                      <Form.Item name="note" label="Ghi chú">
                        <Input placeholder="Không bắt buộc" maxLength={1000} />
                      </Form.Item>
                    </>
                  )}
                </Form>
              </Col>
            </Row>

            <Typography.Title level={5} style={{ marginTop: 8 }}>
              Sản phẩm ({items.length}) — tổng các dòng: {formatVND(totalItems)}
            </Typography.Title>
            <Table
              rowKey="key"
              size="small"
              pagination={false}
              dataSource={items}
              scroll={{ x: 760 }}
              columns={[
                {
                  title: "Tên sản phẩm",
                  dataIndex: "name",
                  render: (v: string, r, idx) => (
                    <Input
                      size="small"
                      value={v}
                      disabled={editing.status !== "pending"}
                      onChange={(e) => recalcItem(idx, { name: e.target.value })}
                    />
                  ),
                },
                {
                  title: "SL",
                  dataIndex: "quantity",
                  width: 80,
                  render: (v: number, _r, idx) => (
                    <InputNumber
                      size="small"
                      min={0.01}
                      value={v}
                      disabled={editing.status !== "pending"}
                      onChange={(val) => recalcItem(idx, { quantity: Number(val) || 0 })}
                      style={{ width: "100%" }}
                    />
                  ),
                },
                {
                  title: "Đơn vị",
                  dataIndex: "unit",
                  width: 80,
                  render: (v: string, _r, idx) => (
                    <Input
                      size="small"
                      value={v}
                      disabled={editing.status !== "pending"}
                      onChange={(e) => recalcItem(idx, { unit: e.target.value })}
                    />
                  ),
                },
                {
                  title: "Đơn giá",
                  dataIndex: "unit_price",
                  width: 120,
                  render: (v: number, _r, idx) => (
                    <InputNumber
                      size="small"
                      min={0}
                      value={v}
                      disabled={editing.status !== "pending"}
                      onChange={(val) => recalcItem(idx, { unit_price: Number(val) || 0 })}
                      style={{ width: "100%" }}
                    />
                  ),
                },
                {
                  title: "Thành tiền",
                  dataIndex: "total_price",
                  width: 120,
                  align: "right",
                  render: (v: number, _r, idx) => (
                    <InputNumber
                      size="small"
                      min={0}
                      value={v}
                      disabled={editing.status !== "pending"}
                      onChange={(val) => recalcItem(idx, { total_price: Number(val) || 0 })}
                      style={{ width: "100%" }}
                    />
                  ),
                },
                {
                  title: "",
                  width: 40,
                  render: (_, _r, idx) =>
                    editing.status === "pending" ? (
                      <Button
                        size="small"
                        type="text"
                        danger
                        icon={<DeleteOutlined />}
                        onClick={() => setItems((prev) => prev.filter((_, i) => i !== idx))}
                        aria-label="Xóa dòng"
                      />
                    ) : null,
                },
              ]}
            />
            {editing.status === "pending" && (
              <Button type="dashed" block icon={<PlusOutlined />} onClick={addItem} style={{ marginTop: 8 }}>
                Thêm dòng sản phẩm
              </Button>
            )}
          </>
        )}
      </Modal>

      <Modal open={!!preview} footer={null} onCancel={() => setPreview(null)} width={760} title="Ảnh hóa đơn">
        {preview && <img src={preview} alt="Ảnh hóa đơn" style={{ width: "100%", borderRadius: 8 }} />}
      </Modal>
    </div>
  );
}
