import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { LockOutlined, MailOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Form, Input, Typography } from "antd";
import { useAuth } from "@/context/AuthContext";
import { errorMessage } from "@/services/http";

export default function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user) return <Navigate to={(location.state as { from?: string })?.from || "/"} replace />;

  const onFinish = async (values: { email: string; password: string }) => {
    setLoading(true);
    setError(null);
    try {
      await login(values.email, values.password);
      navigate((location.state as { from?: string })?.from || "/", { replace: true });
    } catch (e) {
      setError(errorMessage(e, "Đăng nhập thất bại"));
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
      <Card style={{ width: "100%", maxWidth: 420, boxShadow: "0 20px 50px rgba(99,102,241,0.15)" }}>
        <div style={{ textAlign: "center", marginBottom: 20 }}>
          <div
            style={{
              width: 56,
              height: 56,
              margin: "0 auto 12px",
              borderRadius: 16,
              background: "linear-gradient(135deg,#6366f1,#22d3ee)",
              color: "#fff",
              fontSize: 28,
              fontWeight: 800,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            S
          </div>
          <Typography.Title level={3} style={{ marginBottom: 4 }}>
            SmartSpend AI
          </Typography.Title>
          <Typography.Text type="secondary">Quản lý chi tiêu thông minh cùng AI</Typography.Text>
        </div>
        {error && <Alert type="error" message={error} showIcon style={{ marginBottom: 16 }} />}
        <Form layout="vertical" onFinish={onFinish} requiredMark={false} initialValues={{ email: "demo@smartspend.vn", password: "" }}>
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
          <Form.Item name="password" label="Mật khẩu" rules={[{ required: true, message: "Vui lòng nhập mật khẩu" }]}>
            <Input.Password prefix={<LockOutlined />} placeholder="••••••••" size="large" autoComplete="current-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block size="large" loading={loading}>
            Đăng nhập
          </Button>
        </Form>
        <div style={{ textAlign: "center", marginTop: 16 }}>
          <Typography.Text type="secondary">Chưa có tài khoản? </Typography.Text>
          <Link to="/register">Đăng ký ngay</Link>
        </div>
        <Alert
          style={{ marginTop: 16 }}
          type="info"
          showIcon
          message="Tài khoản demo"
          description={
            <span>
              Email: <b>demo@smartspend.vn</b> — Mật khẩu: <b>Demo@12345</b> (sau khi chạy seed)
            </span>
          }
        />
      </Card>
    </div>
  );
}
