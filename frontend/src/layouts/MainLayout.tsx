import { useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChartOutlined,
  BellOutlined,
  BulbOutlined,
  CalendarOutlined,
  DashboardOutlined,
  FileImageOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  MoonOutlined,
  RobotOutlined,
  SaveOutlined,
  SettingOutlined,
  SunOutlined,
  TransactionOutlined,
  WalletOutlined,
} from "@ant-design/icons";
import { Avatar, Badge, Button, Dropdown, Grid, Layout, Menu, Space, Tooltip, Typography } from "antd";
import { useAuth } from "@/context/AuthContext";
import { useAlerts } from "@/context/AlertsContext";
import { userApi } from "@/services/api";

const { Header, Sider, Content } = Layout;
const { Text } = Typography;

const MAIN_MENU = [
  { key: "/", icon: <DashboardOutlined />, label: "Tổng quan" },
  { key: "/chat", icon: <RobotOutlined />, label: "Trợ lý AI" },
  { key: "/transactions", icon: <TransactionOutlined />, label: "Giao dịch" },
  { key: "/wallets", icon: <WalletOutlined />, label: "Ví & Ngân sách" },
  { key: "/savings-goals", icon: <SaveOutlined />, label: "Quỹ tiết kiệm" },
  { key: "/meal-plans", icon: <CalendarOutlined />, label: "Kế hoạch bữa ăn" },
  { key: "/reports", icon: <BarChartOutlined />, label: "Báo cáo" },
];

const UTILITY_MENU = [
  { key: "/receipts", icon: <FileImageOutlined />, label: "Quét hóa đơn" },
  { key: "/settings", icon: <SettingOutlined />, label: "Cài đặt" },
];

const MENU = [
  ...MAIN_MENU,
  { type: "divider" as const },
  ...UTILITY_MENU,
];

export default function MainLayout() {
  const { user, logout, themeMode, setThemeMode, refreshUser } = useAuth();
  const { unread } = useAlerts();
  const location = useLocation();
  const navigate = useNavigate();
  const screens = Grid.useBreakpoint();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const isMobile = !screens.md;

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const selectedKey =
    MENU.map((m) => ("key" in m ? m.key : ""))
      .filter((k): k is string => !!k && k !== "/")
      .sort((a, b) => b.length - a.length)
      .find((k) => location.pathname === k || location.pathname.startsWith(k + "/")) || "/";

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const handleToggleTheme = async () => {
    const next = themeMode === "dark" ? "light" : "dark";
    setThemeMode(next);
    try {
      await userApi.updateSettings({ theme: next });
    } catch {
      // không chặn nếu lưu thất bại
    }
  };

  const avatarUrl = user?.avatar_url || undefined;

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        width={240}
        collapsedWidth={isMobile ? 0 : 72}
        collapsed={isMobile ? false : collapsed}
        trigger={null}
        style={{
          position: "fixed",
          left: 0,
          top: 0,
          bottom: 0,
          zIndex: 100,
          overflow: "auto",
          borderRight: "1px solid rgba(148,163,184,0.18)",
          transform: isMobile ? (mobileOpen ? "translateX(0)" : "translateX(-100%)") : "translateX(0)",
          transition: "transform 0.2s ease",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            padding: "18px 20px",
            cursor: "pointer",
          }}
          onClick={() => navigate("/")}
        >
          <div
            style={{
              width: 36,
              height: 36,
              borderRadius: 10,
              background: "linear-gradient(135deg,#6366f1,#22d3ee)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "#fff",
              fontWeight: 800,
              fontSize: 18,
              flexShrink: 0,
            }}
          >
            S
          </div>
          {!collapsed && (
            <div style={{ lineHeight: 1.15 }}>
              <div style={{ fontWeight: 800, fontSize: 16 }}>SmartSpend</div>
              <div style={{ fontSize: 11, color: "#94a3b8" }}>AI quản lý chi tiêu</div>
            </div>
          )}
        </div>
        <Menu
          mode="inline"
          theme={themeMode === "dark" ? "dark" : "light"}
          selectedKeys={[selectedKey]}
          items={MENU}
          onClick={({ key }) => navigate(key)}
          style={{ background: "transparent", borderInlineEnd: "none" }}
        />
      </Sider>

      {isMobile && mobileOpen && (
        <div
          onClick={() => setMobileOpen(false)}
          style={{ position: "fixed", inset: 0, background: "rgba(15,23,42,0.45)", zIndex: 90 }}
        />
      )}

      <Layout style={{ marginLeft: isMobile ? 0 : collapsed ? 72 : 240, transition: "margin-left 0.2s ease" }}>
        <Header
          style={{
            position: "sticky",
            top: 0,
            zIndex: 50,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "0 16px",
            borderBottom: "1px solid rgba(148,163,184,0.18)",
            height: 64,
          }}
        >
          <Button
            type="text"
            icon={isMobile ? <MenuUnfoldOutlined /> : collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={() => (isMobile ? setMobileOpen((v) => !v) : setCollapsed((v) => !v))}
            aria-label="Mở/đóng menu"
          />
          <Space size={8}>
            <Tooltip title={themeMode === "dark" ? "Chuyển giao diện sáng" : "Chuyển giao diện tối"}>
              <Button
                type="text"
                icon={themeMode === "dark" ? <SunOutlined /> : <MoonOutlined />}
                onClick={handleToggleTheme}
              />
            </Tooltip>
            <Tooltip title="Cảnh báo chưa đọc">
              <Badge count={unread} size="small" overflowCount={99}>
                <Button type="text" icon={<BellOutlined />} onClick={() => navigate("/alerts")} />
              </Badge>
            </Tooltip>
            <Dropdown
              menu={{
                items: [
                  { key: "settings", icon: <SettingOutlined />, label: "Cài đặt", onClick: () => navigate("/settings") },
                  { key: "ai", icon: <BulbOutlined />, label: "Trợ lý AI", onClick: () => navigate("/chat") },
                  { key: "alerts", icon: <BellOutlined />, label: "Cảnh báo", onClick: () => navigate("/alerts") },
                  { key: "foods", icon: <WalletOutlined />, label: "Dữ liệu thực phẩm & món ăn", onClick: () => navigate("/foods") },
                  { key: "shopping", icon: <CalendarOutlined />, label: "Danh sách đi chợ", onClick: () => navigate("/shopping-lists") },
                  { type: "divider" },
                  { key: "logout", icon: <LogoutOutlined />, label: "Đăng xuất", danger: true, onClick: handleLogout },
                ],
              }}
              trigger={["click"]}
            >
              <Space style={{ cursor: "pointer" }} size={8}>
                <Avatar src={avatarUrl || undefined} style={{ background: "#6366f1" }}>
                  {(user?.full_name || user?.email || "U").charAt(0).toUpperCase()}
                </Avatar>
                {!isMobile && (
                  <div style={{ lineHeight: 1.2, maxWidth: 160 }}>
                    <Text strong ellipsis style={{ display: "block" }}>
                      {user?.full_name || "Người dùng"}
                    </Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {user?.email}
                    </Text>
                  </div>
                )}
              </Space>
            </Dropdown>
          </Space>
        </Header>

        <Content style={{ padding: isMobile ? 12 : 24, maxWidth: 1440, width: "100%", margin: "0 auto" }}>
          <Outlet context={{ refreshUser }} />
        </Content>
      </Layout>
    </Layout>
  );
}

export function PageHeader({ title, subtitle, extra }: { title: string; subtitle?: string; extra?: React.ReactNode }) {
  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        gap: 12,
        justifyContent: "space-between",
        alignItems: "flex-start",
        marginBottom: 18,
      }}
    >
      <div>
        <Typography.Title level={3} style={{ margin: 0 }}>
          {title}
        </Typography.Title>
        {subtitle && <Text type="secondary">{subtitle}</Text>}
      </div>
      {extra && <Space wrap>{extra}</Space>}
    </div>
  );
}

export function BrandLink() {
  return <Link to="/" style={{ fontWeight: 800, color: "#6366f1" }}>SmartSpend AI</Link>;
}
