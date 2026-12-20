import { useState } from "react";
import { CheckOutlined, DeleteOutlined, ReloadOutlined } from "@ant-design/icons";
import {
  Alert,
  App,
  Badge,
  Button,
  Card,
  Empty,
  List,
  Segmented,
  Space,
  Tag,
  Typography,
} from "antd";
import { PageHeader } from "@/layouts/MainLayout";
import { useAlerts } from "@/context/AlertsContext";
import { alertApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { formatDateTime } from "@/utils/format";

const TYPE_LABELS: Record<string, string> = {
  budget_threshold: "Ngưỡng ngân sách",
  food_spending_spike: "Chi ăn uống tăng",
  large_transaction: "Giao dịch lớn",
  shopping_frequency: "Tần suất mua sắm",
  budget_runout_risk: "Nguy cơ hết ngân sách",
};

export default function AlertsPage() {
  const { message } = App.useApp();
  const { alerts, unread, refresh } = useAlerts();
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [busy, setBusy] = useState(false);

  const visible = filter === "unread" ? alerts.filter((a) => !a.is_read) : alerts;

  const markRead = async (id: string) => {
    try {
      await alertApi.markRead(id);
      await refresh();
    } catch (e) {
      message.error(errorMessage(e, "Không cập nhật được cảnh báo"));
    }
  };

  const markAll = async () => {
    setBusy(true);
    try {
      await alertApi.markAllRead();
      message.success("Đã đánh dấu tất cả là đã đọc");
      await refresh();
    } catch (e) {
      message.error(errorMessage(e, "Không cập nhật được cảnh báo"));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: string) => {
    try {
      await alertApi.remove(id);
      await refresh();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được cảnh báo"));
    }
  };

  return (
    <div>
      <PageHeader
        title="Cảnh báo chi tiêu"
        subtitle="Phát hiện vượt ngân sách, chi tiêu bất thường và giao dịch lớn"
        extra={
          <Space wrap>
            <Button icon={<ReloadOutlined />} onClick={() => void refresh()}>
              Làm mới
            </Button>
            <Button icon={<CheckOutlined />} onClick={markAll} loading={busy} disabled={unread === 0}>
              Đánh dấu tất cả đã đọc
            </Button>
          </Space>
        }
      />

      <Card>
        <div style={{ marginBottom: 16, display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
          <Segmented
            value={filter}
            onChange={(v) => setFilter(v as "all" | "unread")}
            options={[
              { value: "all", label: `Tất cả (${alerts.length})` },
              { value: "unread", label: `Chưa đọc (${unread})` },
            ]}
          />
          <Typography.Text type="secondary">
            Cảnh báo được tạo tự động bởi quy tắc backend (không dùng ML).
          </Typography.Text>
        </div>

        {visible.length === 0 ? (
          <Empty description={filter === "unread" ? "Bạn đã đọc tất cả cảnh báo" : "Chưa có cảnh báo nào"} />
        ) : (
          <List
            dataSource={visible}
            renderItem={(a) => (
              <List.Item
                style={{
                  opacity: a.is_read ? 0.65 : 1,
                  background: a.is_read ? undefined : "rgba(99,102,241,0.04)",
                  borderRadius: 10,
                  paddingInline: 12,
                }}
                actions={[
                  !a.is_read && (
                    <Button key="read" size="small" type="link" onClick={() => markRead(a.id)}>
                      Đã đọc
                    </Button>
                  ),
                  <Button key="del" size="small" type="link" danger icon={<DeleteOutlined />} onClick={() => remove(a.id)} aria-label="Xóa cảnh báo" />,
                ].filter(Boolean)}
              >
                <List.Item.Meta
                  avatar={
                    <Badge dot={!a.is_read} offset={[-2, 2]}>
                      <Tag color={a.severity === "danger" ? "red" : a.severity === "warning" ? "orange" : "blue"} style={{ marginTop: 2 }}>
                        {TYPE_LABELS[a.type] || a.type}
                      </Tag>
                    </Badge>
                  }
                  title={<Typography.Text strong={!a.is_read}>{a.title}</Typography.Text>}
                  description={
                    <div>
                      <div>{a.message}</div>
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        {formatDateTime(a.created_at)}
                      </Typography.Text>
                    </div>
                  }
                />
              </List.Item>
            )}
          />
        )}
      </Card>

      <Alert
        style={{ marginTop: 16 }}
        type="info"
        showIcon
        message="Các loại cảnh báo hiện có"
        description="Vượt ngân sách & ngưỡng 80/90/100% · Chi ăn uống tăng bất thường · Giao dịch lớn so với trung bình · Tần suất mua sắm tăng · Nguy cơ hết ngân sách trước cuối tháng."
      />
    </div>
  );
}
