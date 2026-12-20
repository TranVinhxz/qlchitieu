import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { LockOutlined, MailOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Form, Input, Typography } from "antd";
import { useAuth } from "@/context/AuthContext";
import { errorMessage } from "@/services/http";

export default function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user) return <Navigate to="/" replace />;

  const onFinish = async (values: { full_name: string; email: string; password: string; confirm: string }) => {
    setLoading(true);
    setError(null);
    try {
      await register(values.full_name, values.email, values.password);
      navigate("/", { replace: true });
    } catch (e) {
      setError(errorMessage(e, "Đăng ký thất bại"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 16,
        background: "linear-gradient(135deg,#eef2ff 0%,#f0fdfa 50%,#faf5ff 100%)",
      }}
    >
      <Card style={{ width: "100%", maxWidth: 440, boxShadow: "0 20px 50px rgba(99,102,241,0.15)" }}>
        <div style={{ textAlign: "center", marginBottom: 20 }}>
          <Typography.Title level={3} style={{ marginBottom: 4 }}>
            Tạo tài khoản
          </Typography.Title>
          <Typography.Text type="secondary">Bắt đầu quản lý chi tiêu thông minh ngay hôm nay</Typography.Text>
        </div>
        {error && <Alert type="error" message={error} showIcon style={{ marginBottom: 16 }} />}
        <Form layout="vertical" onFinish={onFinish} requiredMark={false}>
          <Form.Item
            name="full_name"
            label="Họ và tên"
            rules={[{ required: true, message: "Vui lòng nhập họ tên" }, { max: 120, message: "Tối đa 120 ký tự" }]}
          >
            <Input prefix={<UserOutlined />} placeholder="Nguyễn Văn A" size="large" />
          </Form.Item>
          <Form.Item
            name="email"
            label="Email"
            rules={[
              { required: true, message: "Vui lòng nhập email" },
              { type: "email", message: "Email không hợp lệ" },
            ]}
          >
            <Input prefix={<MailOutlined />} placeholder="ban@example.com" size="large" autoComplete="email" />
          </Form.Item>
          <Form.Item
            name="password"
            label="Mật khẩu"
            rules={[
              { required: true, message: "Vui lòng nhập mật khẩu" },
              { min: 8, message: "Mật khẩu tối thiểu 8 ký tự" },
              {
                pattern: /^(?=.*[A-Za-z])(?=.*\d).+$/,
                message: "Mật khẩu phải có ít nhất 1 chữ cái và 1 chữ số",
              },
            ]}
            hasFeedback
          >
            <Input.Password prefix={<LockOutlined />} placeholder="Tối thiểu 8 ký tự, có chữ và số" size="large" />
          </Form.Item>
          <Form.Item
            name="confirm"
            label="Xác nhận mật khẩu"
            dependencies={["password"]}
            hasFeedback
            rules={[
              { required: true, message: "Vui lòng nhập lại mật khẩu" },
              ({ getFieldValue }) => ({
                validator(_, value) {
                  if (!value || getFieldValue("password") === value) return Promise.resolve();
                  return Promise.reject(new Error("Mật khẩu xác nhận không khớp"));
                },
              }),
            ]}
          >
            <Input.Password prefix={<LockOutlined />} placeholder="Nhập lại mật khẩu" size="large" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block size="large" loading={loading}>
            Đăng ký
          </Button>
        </Form>
        <div style={{ textAlign: "center", marginTop: 16 }}>
          <Typography.Text type="secondary">Đã có tài khoản? </Typography.Text>
          <Link to="/login">Đăng nhập</Link>
        </div>
      </Card>
    </div>
  );
}
