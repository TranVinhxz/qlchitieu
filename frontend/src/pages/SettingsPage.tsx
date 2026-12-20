import { useEffect, useState } from "react";
import {
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  ReloadOutlined,
  UploadOutlined,
  UserOutlined,
} from "@ant-design/icons";
import {
  Alert,
  App,
  Avatar,
  Button,
  Card,
  Col,
  Divider,
  Form,
  Input,
  InputNumber,
  List,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Switch,
  Tabs,
  Tag,
  Typography,
  Upload,
} from "antd";
import { PageHeader } from "@/layouts/MainLayout";
import { useAuth } from "@/context/AuthContext";
import { categoryApi, systemApi, userApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { PERSONA_LABELS } from "@/utils/format";
import type { Category, ServiceStatus } from "@/types";

const PERSONA_DESC: Record<string, string> = {
  gentle: "Thân thiện, động viên, không phán xét",
  direct: "Phân tích trực tiếp, chỉ rõ vấn đề",
  strict: "Hài hước, nhắc nhở dứt khoát nhưng không xúc phạm",
};

export default function SettingsPage() {
  const { message } = App.useApp();
  const { user, settings, refreshUser, refreshSettings, themeMode, setThemeMode } = useAuth();
  const [profileForm] = Form.useForm();
  const [passwordForm] = Form.useForm();
  const [settingsForm] = Form.useForm();
  const [categoryForm] = Form.useForm();
  const [saving, setSaving] = useState<string | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [catModal, setCatModal] = useState(false);
  const [editingCat, setEditingCat] = useState<Category | null>(null);
  const [services, setServices] = useState<ServiceStatus | null>(null);

  const loadCategories = async () => {
    try {
      const { data } = await categoryApi.list();
      setCategories(data);
    } catch {
      // bỏ qua
    }
  };

  useEffect(() => {
    void loadCategories();
    systemApi.services().then((r) => setServices(r.data)).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (user) profileForm.setFieldsValue({ full_name: user.full_name });
  }, [user, profileForm]);

  useEffect(() => {
    if (settings) {
      settingsForm.setFieldsValue({
        monthly_income: settings.monthly_income,
        savings_target: settings.savings_target,
        savings_rate: settings.savings_rate,
        ai_persona: settings.ai_persona,
        daily_food_budget: settings.daily_food_budget,
        weekly_food_budget: settings.weekly_food_budget,
        people_count: settings.people_count,
        dietary_goal: settings.dietary_goal,
        max_cook_minutes: settings.max_cook_minutes,
        preferred_foods: settings.preferred_foods,
        disliked_foods: settings.disliked_foods,
      });
    }
  }, [settings, settingsForm]);

  const saveProfile = async () => {
    try {
      const values = await profileForm.validateFields();
      setSaving("profile");
      await userApi.updateProfile({ full_name: values.full_name });
      await refreshUser();
      message.success("Đã cập nhật hồ sơ");
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không cập nhật được hồ sơ"));
    } finally {
      setSaving(null);
    }
  };

  const uploadAvatar = async (file: File) => {
    if (file.size > 2 * 1024 * 1024) {
      message.error("Ảnh đại diện tối đa 2MB");
      return false;
    }
    try {
      await userApi.uploadAvatar(file);
      await refreshUser();
      message.success("Đã cập nhật ảnh đại diện");
    } catch (e) {
      message.error(errorMessage(e, "Không tải được ảnh đại diện"));
    }
    return false;
  };

  const changePassword = async () => {
    try {
      const values = await passwordForm.validateFields();
      setSaving("password");
      await userApi.changePassword(values.current_password, values.new_password);
      message.success("Đã đổi mật khẩu");
      passwordForm.resetFields();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không đổi được mật khẩu"));
    } finally {
      setSaving(null);
    }
  };

  const saveSettings = async () => {
    try {
      const values = await settingsForm.validateFields();
      setSaving("settings");
      await userApi.updateSettings(values);
      await refreshSettings();
      message.success("Đã lưu cài đặt");
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được cài đặt"));
    } finally {
      setSaving(null);
    }
  };

  const openCatModal = (cat?: Category) => {
    setEditingCat(cat || null);
    categoryForm.resetFields();
    if (cat) categoryForm.setFieldsValue({ name: cat.name, icon: cat.icon, color: cat.color });
    else categoryForm.setFieldsValue({ type: "expense", color: "#6366f1", icon: "EllipsisOutlined" });
    setCatModal(true);
  };

  const submitCategory = async () => {
    try {
      const values = await categoryForm.validateFields();
      setSaving("category");
      if (editingCat) {
        await categoryApi.update(editingCat.id, { name: values.name, color: values.color, icon: values.icon });
        message.success("Đã cập nhật danh mục");
      } else {
        await categoryApi.create(values);
        message.success("Đã tạo danh mục");
      }
      setCatModal(false);
      await loadCategories();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được danh mục"));
    } finally {
      setSaving(null);
    }
  };

  const removeCategory = async (cat: Category) => {
    try {
      await categoryApi.remove(cat.id);
      message.success("Đã xóa danh mục");
      await loadCategories();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được danh mục"));
    }
  };

  const moneyProps = {
    formatter: (v: number | string | undefined) => (v ? `${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : ""),
    parser: (v: string | undefined) => Number((v || "").replace(/\./g, "")) as unknown as number,
    style: { width: "100%" },
  };

  return (
    <div>
      <PageHeader title="Cài đặt tài khoản" subtitle="Hồ sơ, bảo mật, phong cách AI, ngân sách ăn uống và danh mục" />

      <Tabs
        defaultActiveKey="profile"
        items={[
          {
            key: "profile",
            label: "Hồ sơ",
            children: (
              <Row gutter={[16, 16]}>
                <Col xs={24} md={10}>
                  <Card title="Ảnh đại diện">
                    <div style={{ textAlign: "center", padding: "12px 0" }}>
                      <Avatar
                        size={96}
                        src={user?.avatar_url || undefined}
                        icon={<UserOutlined />}
                        style={{ background: "#6366f1" }}
                      />
                      <div style={{ marginTop: 12 }}>
                        <Upload accept="image/jpeg,image/png,image/webp" showUploadList={false} beforeUpload={uploadAvatar}>
                          <Button icon={<UploadOutlined />}>Tải ảnh đại diện lên</Button>
                        </Upload>
                      </div>
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        JPG, PNG, WEBP · tối đa 2MB
                      </Typography.Text>
                    </div>
                    <Divider />
                    <Typography.Text type="secondary">Email đăng nhập</Typography.Text>
                    <div><Typography.Text strong>{user?.email}</Typography.Text></div>
                  </Card>
                </Col>
                <Col xs={24} md={14}>
                  <Card title="Thông tin cá nhân">
                    <Form form={profileForm} layout="vertical" requiredMark={false}>
                      <Form.Item name="full_name" label="Họ và tên" rules={[{ required: true, message: "Nhập họ tên" }, { max: 120 }]}>
                        <Input />
                      </Form.Item>
                      <Button type="primary" onClick={saveProfile} loading={saving === "profile"}>
                        Lưu hồ sơ
                      </Button>
                    </Form>
                    <Divider />
                    <Typography.Title level={5}>Đổi mật khẩu</Typography.Title>
                    <Form form={passwordForm} layout="vertical" requiredMark={false}>
                      <Form.Item name="current_password" label="Mật khẩu hiện tại" rules={[{ required: true, message: "Nhập mật khẩu hiện tại" }]}>
                        <Input.Password autoComplete="current-password" />
                      </Form.Item>
                      <Row gutter={12}>
                        <Col xs={24} sm={12}>
                          <Form.Item
                            name="new_password"
                            label="Mật khẩu mới"
                            rules={[
                              { required: true, message: "Nhập mật khẩu mới" },
                              { min: 8, message: "Tối thiểu 8 ký tự" },
                              { pattern: /^(?=.*[A-Za-z])(?=.*\d).+$/, message: "Cần ít nhất 1 chữ cái và 1 chữ số" },
                            ]}
                          >
                            <Input.Password autoComplete="new-password" />
                          </Form.Item>
                        </Col>
                        <Col xs={24} sm={12}>
                          <Form.Item
                            name="confirm_password"
                            label="Xác nhận mật khẩu mới"
                            dependencies={["new_password"]}
                            rules={[
                              { required: true, message: "Nhập lại mật khẩu mới" },
                              ({ getFieldValue }) => ({
                                validator(_, value) {
                                  if (!value || getFieldValue("new_password") === value) return Promise.resolve();
                                  return Promise.reject(new Error("Mật khẩu không khớp"));
                                },
                              }),
                            ]}
                          >
                            <Input.Password autoComplete="new-password" />
                          </Form.Item>
                        </Col>
                      </Row>
                      <Button onClick={changePassword} loading={saving === "password"}>
                        Đổi mật khẩu
                      </Button>
                    </Form>
                  </Card>
                </Col>
              </Row>
            ),
          },
          {
            key: "finance",
            label: "Tài chính & AI",
            children: (
              <Card title="Cài đặt tài chính và phong cách tư vấn AI">
                <Form form={settingsForm} layout="vertical" requiredMark={false} onFinish={saveSettings}>
                  <Row gutter={16}>
                    <Col xs={24} sm={12}>
                      <Form.Item name="monthly_income" label="Thu nhập hàng tháng (VNĐ)">
                        <InputNumber {...moneyProps} min={0} step={100000} />
                      </Form.Item>
                    </Col>
                    <Col xs={24} sm={12}>
                      <Form.Item name="savings_target" label="Mục tiêu tiết kiệm hàng tháng (VNĐ)">
                        <InputNumber {...moneyProps} min={0} step={100000} />
                      </Form.Item>
                    </Col>
                    <Col xs={24} sm={12}>
                      <Form.Item name="savings_rate" label="Tỷ lệ tiết kiệm mục tiêu (%)">
                        <InputNumber style={{ width: "100%" }} min={0} max={100} />
                      </Form.Item>
                    </Col>
                    <Col xs={24} sm={12}>
                      <Form.Item name="ai_persona" label="Phong cách tư vấn AI">
                        <Select
                          options={Object.entries(PERSONA_LABELS).map(([value, label]) => ({
                            value,
                            label: `${label} — ${PERSONA_DESC[value]}`,
                          }))}
                        />
                      </Form.Item>
                    </Col>
                  </Row>
                  <Divider orientation="left" plain>Ngân sách ăn uống</Divider>
                  <Row gutter={16}>
                    <Col xs={24} sm={12}>
                      <Form.Item name="daily_food_budget" label="Ngân sách ăn uống mỗi ngày (VNĐ)">
                        <InputNumber {...moneyProps} min={0} step={5000} />
                      </Form.Item>
                    </Col>
                    <Col xs={24} sm={12}>
                      <Form.Item name="weekly_food_budget" label="Ngân sách ăn uống mỗi tuần (VNĐ)">
                        <InputNumber {...moneyProps} min={0} step={10000} />
                      </Form.Item>
                    </Col>
                    <Col xs={24} sm={12}>
                      <Form.Item name="people_count" label="Số người ăn">
                        <InputNumber style={{ width: "100%" }} min={1} max={30} />
                      </Form.Item>
                    </Col>
                    <Col xs={24} sm={12}>
                      <Form.Item name="max_cook_minutes" label="Thời gian nấu tối đa (phút)">
                        <InputNumber style={{ width: "100%" }} min={5} max={240} step={5} />
                      </Form.Item>
                    </Col>
                    <Col xs={24} sm={12}>
                      <Form.Item name="preferred_foods" label="Sở thích món ăn">
                        <Select mode="tags" open={false} tokenSeparators={[","]} placeholder="VD: trứng, rau, cá" />
                      </Form.Item>
                    </Col>
                    <Col xs={24} sm={12}>
                      <Form.Item name="disliked_foods" label="Món không thích">
                        <Select mode="tags" open={false} tokenSeparators={[","]} placeholder="VD: hải sản" />
                      </Form.Item>
                    </Col>
                    <Col xs={24}>
                      <Form.Item name="dietary_goal" label="Mục tiêu ăn uống">
                        <Input placeholder="VD: Ăn uống tiết kiệm, đủ chất" maxLength={120} />
                      </Form.Item>
                    </Col>
                  </Row>
                  <Divider orientation="left" plain>Giao diện</Divider>
                  <Form.Item label="Chế độ tối (Dark mode)">
                    <Switch
                      checked={themeMode === "dark"}
                      onChange={async (checked) => {
                        setThemeMode(checked ? "dark" : "light");
                        try {
                          await userApi.updateSettings({ theme: checked ? "dark" : "light" });
                        } catch {
                          // bỏ qua
                        }
                      }}
                    />
                  </Form.Item>
                  <Button type="primary" htmlType="submit" loading={saving === "settings"}>
                    Lưu cài đặt
                  </Button>
                </Form>
              </Card>
            ),
          },
          {
            key: "categories",
            label: "Danh mục",
            children: (
              <Card
                title="Danh mục thu chi"
                extra={
                  <Space>
                    <Button icon={<ReloadOutlined />} onClick={() => void loadCategories()}>Tải lại</Button>
                    <Button type="primary" icon={<PlusOutlined />} onClick={() => openCatModal()}>Thêm danh mục</Button>
                  </Space>
                }
              >
                <Alert
                  type="info"
                  showIcon
                  style={{ marginBottom: 12 }}
                  message="Danh mục mặc định của hệ thống không thể sửa/xóa. Bạn có thể thêm danh mục riêng cho tài khoản của mình."
                />
                <List
                  dataSource={categories}
                  renderItem={(c) => (
                    <List.Item
                      actions={
                        c.is_default || c.user_id === null
                          ? [<Tag key="sys">Mặc định</Tag>]
                          : [
                              <Button key="edit" size="small" type="text" icon={<EditOutlined />} onClick={() => openCatModal(c)} aria-label="Sửa" />,
                              <Popconfirm key="del" title="Xóa danh mục này?" onConfirm={() => removeCategory(c)} okText="Xóa" cancelText="Hủy">
                                <Button size="small" type="text" danger icon={<DeleteOutlined />} aria-label="Xóa" />
                              </Popconfirm>,
                            ]
                      }
                    >
                      <List.Item.Meta
                        avatar={<span style={{ width: 16, height: 16, borderRadius: 4, background: c.color, display: "inline-block", marginTop: 4 }} />}
                        title={<Space>{c.name} <Tag color={c.type === "income" ? "green" : "red"}>{c.type === "income" ? "Thu" : "Chi"}</Tag></Space>}
                        description={c.is_default ? "Danh mục mặc định" : "Danh mục tùy chỉnh"}
                      />
                    </List.Item>
                  )}
                />
              </Card>
            ),
          },
          {
            key: "services",
            label: "Dịch vụ AI",
            children: (
              <Card
                title="Trạng thái các dịch vụ"
                extra={<Button onClick={() => systemApi.services().then((r) => setServices(r.data)).catch(() => undefined)}>Kiểm tra lại</Button>}
              >
                {services ? (
                  <Space direction="vertical" size={12} style={{ width: "100%" }}>
                    <Alert
                      type={services.ollama.available ? "success" : "error"}
                      showIcon
                      message={`Ollama (${services.ollama.base_url})`}
                      description={
                        services.ollama.available
                          ? `Đang chạy. Model ${services.ollama.model}: ${services.ollama.model_available ? "sẵn sàng" : "chưa có (chạy: ollama pull " + services.ollama.model + ")"}. Model embedding ${services.ollama.embed_model}: ${services.ollama.embed_model_available ? "sẵn sàng" : "chưa có (chạy: ollama pull " + services.ollama.embed_model + ")"}.`
                          : `Không kết nối được. Hãy chạy "ollama serve". ${services.ollama.error || ""}`
                      }
                    />
                    <Alert
                      type={services.rag.qdrant_available ? "success" : "warning"}
                      showIcon
                      message={`Qdrant RAG (${services.rag.qdrant_url})`}
                      description={
                        services.rag.qdrant_available
                          ? `Đang chạy. Collection: ${services.rag.collection}. Vector cục bộ dự phòng: ${services.rag.local_vectors}.`
                          : `Qdrant chưa chạy — RAG dùng vector store cục bộ (${services.rag.local_vectors} vector). Chạy Qdrant bằng Docker: docker run -p 6333:6333 qdrant/qdrant`
                      }
                    />
                    <Alert
                      type={services.ocr.paddle || services.ocr.tesseract ? "success" : "error"}
                      showIcon
                      message="OCR"
                      description={
                        services.ocr.paddle
                          ? "PaddleOCR (RapidOCR ONNX) sẵn sàng."
                          : services.ocr.tesseract
                            ? "Dùng Tesseract (chưa có PaddleOCR)."
                            : `Chưa có engine OCR. ${services.ocr.paddle_error || "Hãy cài PaddleOCR theo README."}`
                      }
                    />
                  </Space>
                ) : (
                  <Typography.Text type="secondary">Đang kiểm tra...</Typography.Text>
                )}
              </Card>
            ),
          },
        ]}
      />

      <Modal
        title={editingCat ? "Sửa danh mục" : "Thêm danh mục"}
        open={catModal}
        onCancel={() => setCatModal(false)}
        onOk={submitCategory}
        confirmLoading={saving === "category"}
        okText={editingCat ? "Cập nhật" : "Thêm"}
        cancelText="Hủy"
        destroyOnClose
      >
        <Form form={categoryForm} layout="vertical" requiredMark={false} preserve={false}>
          {!editingCat && (
            <Form.Item name="type" label="Loại danh mục" rules={[{ required: true }]}>
              <Select options={[{ value: "expense", label: "Chi tiêu" }, { value: "income", label: "Thu nhập" }]} />
            </Form.Item>
          )}
          <Form.Item name="name" label="Tên danh mục" rules={[{ required: true, message: "Nhập tên danh mục" }, { max: 100 }]}>
            <Input placeholder="VD: Thú cưng, Du lịch..." />
          </Form.Item>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="color" label="Màu sắc">
                <Input type="color" style={{ padding: 2, height: 40 }} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="icon" label="Icon (tên Ant Design)">
                <Input placeholder="EllipsisOutlined" />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>
    </div>
  );
}
