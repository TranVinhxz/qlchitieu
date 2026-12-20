import { useEffect, useState } from "react";
import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
import {
  App,
  Button,
  Card,
  Checkbox,
  Col,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Space,
  Tag,
  Typography,
} from "antd";
import { PageHeader } from "@/layouts/MainLayout";
import { shoppingApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { useApi } from "@/hooks/useApi";
import { formatDate, formatVND } from "@/utils/format";
import type { ShoppingList } from "@/types";

export default function ShoppingListsPage() {
  const { message } = App.useApp();
  const { data: lists, loading, reload } = useApi<ShoppingList[]>(() => shoppingApi.list().then((r) => r.data));
  const [active, setActive] = useState<ShoppingList | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [addItemOpen, setAddItemOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [listForm] = Form.useForm();
  const [itemForm] = Form.useForm();

  useEffect(() => {
    if (!active && lists && lists.length > 0) setActive(lists[0]);
  }, [lists, active]);

  const selectList = async (id: string) => {
    try {
      const { data } = await shoppingApi.get(id);
      setActive(data);
    } catch (e) {
      message.error(errorMessage(e, "Không tải được danh sách"));
    }
  };

  const createList = async () => {
    try {
      const values = await listForm.validateFields();
      setSaving(true);
      const { data } = await shoppingApi.create(values.title);
      setActive(data);
      setCreateOpen(false);
      message.success("Đã tạo danh sách đi chợ");
      await reload();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không tạo được danh sách"));
    } finally {
      setSaving(false);
    }
  };

  const addItem = async () => {
    if (!active) return;
    try {
      const values = await itemForm.validateFields();
      setSaving(true);
      const { data } = await shoppingApi.addItem(active.id, {
        name: values.name,
        quantity: values.quantity,
        unit: values.unit || "",
        estimated_price: values.estimated_price || 0,
      });
      setActive(data);
      setAddItemOpen(false);
      await reload();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không thêm được nguyên liệu"));
    } finally {
      setSaving(false);
    }
  };

  const toggleChecked = async (itemId: string, checked: boolean) => {
    if (!active) return;
    try {
      const { data } = await shoppingApi.updateItem(active.id, itemId, { is_checked: checked });
      setActive(data);
    } catch (e) {
      message.error(errorMessage(e, "Không cập nhật được"));
    }
  };

  const updatePrice = async (itemId: string, price: number | null) => {
    if (!active || price === null) return;
    try {
      const { data } = await shoppingApi.updateItem(active.id, itemId, { estimated_price: price });
      setActive(data);
      message.success("Đã cập nhật giá (không còn là ước tính)");
    } catch (e) {
      message.error(errorMessage(e, "Không cập nhật được giá"));
    }
  };

  const removeItem = async (itemId: string) => {
    if (!active) return;
    try {
      const { data } = await shoppingApi.removeItem(active.id, itemId);
      setActive(data);
      await reload();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được nguyên liệu"));
    }
  };

  const removeList = async (id: string) => {
    try {
      await shoppingApi.remove(id);
      if (active?.id === id) setActive(null);
      message.success("Đã xóa danh sách");
      await reload();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được danh sách"));
    }
  };

  return (
    <div>
      <PageHeader
        title="Danh sách đi chợ"
        subtitle="Gộp nguyên liệu từ thực đơn hoặc tự thêm — giá lấy từ dữ liệu thực phẩm"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => { listForm.resetFields(); setCreateOpen(true); }}>
            Tạo danh sách
          </Button>
        }
      />

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={8}>
          <Card title="Danh sách của tôi" loading={loading}>
            {(lists || []).length === 0 ? (
              <Empty description="Chưa có danh sách đi chợ" />
            ) : (
              <Space direction="vertical" style={{ width: "100%" }} size={8}>
                {(lists || []).map((l) => (
                  <Card
                    key={l.id}
                    size="small"
                    hoverable
                    onClick={() => void selectList(l.id)}
                    style={{ borderColor: active?.id === l.id ? "#6366f1" : undefined }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                      <div>
                        <Typography.Text strong>{l.title}</Typography.Text>
                        <div style={{ fontSize: 12 }}>
                          <Typography.Text type="secondary">
                            {l.items.length} mục · {formatVND(l.estimated_total)} · {formatDate(l.created_at)}
                          </Typography.Text>
                        </div>
                      </div>
                      <Popconfirm title="Xóa danh sách này?" onConfirm={(e) => { e?.stopPropagation(); void removeList(l.id); }} okText="Xóa" cancelText="Hủy">
                        <Button type="text" size="small" danger icon={<DeleteOutlined />} onClick={(e) => e.stopPropagation()} aria-label="Xóa" />
                      </Popconfirm>
                    </div>
                  </Card>
                ))}
              </Space>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={16}>
          {active ? (
            <Card
              title={active.title}
              extra={
                <Button icon={<PlusOutlined />} onClick={() => { itemForm.resetFields(); itemForm.setFieldsValue({ quantity: 1, estimated_price: 0 }); setAddItemOpen(true); }}>
                  Thêm mục
                </Button>
              }
            >
              <Row gutter={12} style={{ marginBottom: 12 }}>
                <Col xs={12} sm={8}>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>Tổng ước tính</Typography.Text>
                  <div><Typography.Text strong style={{ fontSize: 20 }}>{formatVND(active.estimated_total)}</Typography.Text></div>
                </Col>
                <Col xs={12} sm={8}>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>Đã mua</Typography.Text>
                  <div>
                    <Typography.Text strong style={{ fontSize: 20 }}>
                      {active.items.filter((i) => i.is_checked).length}/{active.items.length}
                    </Typography.Text>
                  </div>
                </Col>
                <Col xs={24} sm={8}>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>Còn phải mua</Typography.Text>
                  <div>
                    <Typography.Text strong style={{ fontSize: 20 }}>
                      {formatVND(active.items.filter((i) => !i.is_checked).reduce((s, i) => s + i.estimated_price, 0))}
                    </Typography.Text>
                  </div>
                </Col>
              </Row>

              {active.items.length === 0 ? (
                <Empty description="Danh sách trống — hãy thêm nguyên liệu" />
              ) : (
                <Space direction="vertical" style={{ width: "100%" }} size={8}>
                  {active.items.map((it) => (
                    <Card key={it.id} size="small" style={{ opacity: it.is_checked ? 0.6 : 1 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                        <Checkbox checked={it.is_checked} onChange={(e) => void toggleChecked(it.id, e.target.checked)} />
                        <div style={{ flex: 1, minWidth: 160 }}>
                          <Typography.Text strong delete={it.is_checked}>{it.name}</Typography.Text>
                          <div style={{ fontSize: 12 }}>
                            <Typography.Text type="secondary">
                              {it.quantity} {it.unit}
                            </Typography.Text>
                          </div>
                        </div>
                        <Tag color={it.price_is_estimated ? "gold" : "green"}>
                          {it.price_is_estimated ? "Ước tính" : "Giá nhập"}
                        </Tag>
                        <InputNumber
                          size="small"
                          defaultValue={it.estimated_price}
                          min={0}
                          step={1000}
                          style={{ width: 130 }}
                          onBlur={(e) => {
                            const v = Number((e.target as HTMLInputElement).value.replace(/\./g, ""));
                            if (!Number.isNaN(v) && v !== it.estimated_price) void updatePrice(it.id, v);
                          }}
                          formatter={(v) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : "0")}
                          parser={(v) => Number((v || "0").replace(/\./g, "")) as unknown as number}
                        />
                        <Popconfirm title="Xóa mục này?" onConfirm={() => removeItem(it.id)} okText="Xóa" cancelText="Hủy">
                          <Button type="text" danger size="small" icon={<DeleteOutlined />} aria-label="Xóa" />
                        </Popconfirm>
                      </div>
                    </Card>
                  ))}
                </Space>
              )}
              <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginTop: 12 }}>
                Giá được lấy từ bảng giá thực phẩm đã nhập. Những dòng gắn "Ước tính" chưa có giá chính xác — bạn có thể sửa trực tiếp để cập nhật.
              </Typography.Paragraph>
            </Card>
          ) : (
            <Card><Empty description="Chọn hoặc tạo một danh sách đi chợ" /></Card>
          )}
        </Col>
      </Row>

      <Modal title="Tạo danh sách đi chợ" open={createOpen} onCancel={() => setCreateOpen(false)} onOk={createList} confirmLoading={saving} okText="Tạo" cancelText="Hủy" destroyOnClose>
        <Form form={listForm} layout="vertical" requiredMark={false}>
          <Form.Item name="title" label="Tên danh sách" rules={[{ required: true, message: "Nhập tên danh sách" }]}>
            <Input placeholder="VD: Đi chợ cuối tuần" maxLength={200} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal title="Thêm nguyên liệu" open={addItemOpen} onCancel={() => setAddItemOpen(false)} onOk={addItem} confirmLoading={saving} okText="Thêm" cancelText="Hủy" destroyOnClose>
        <Form form={itemForm} layout="vertical" requiredMark={false}>
          <Form.Item name="name" label="Tên nguyên liệu" rules={[{ required: true, message: "Nhập tên" }]}>
            <Input placeholder="VD: Trứng gà" />
          </Form.Item>
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item name="quantity" label="Số lượng" rules={[{ required: true }]}>
                <InputNumber style={{ width: "100%" }} min={0.01} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="unit" label="Đơn vị"><Input placeholder="quả, kg..." /></Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="estimated_price" label="Giá ước tính (VNĐ)"><InputNumber style={{ width: "100%" }} min={0} /></Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>
    </div>
  );
}
