import { Layout, Menu } from "antd";
import {
  CalendarOutlined,
  CheckSquareOutlined,
  DatabaseOutlined,
  DownloadOutlined,
  HomeOutlined,
  SettingOutlined,
} from "@ant-design/icons";
import { Outlet, useLocation, useNavigate } from "react-router-dom";

const ITEMS = [
  { key: "/", icon: <HomeOutlined />, label: "工作台" },
  { key: "/parsing", icon: <DownloadOutlined />, label: "视频解析" },
  { key: "/knowledge", icon: <DatabaseOutlined />, label: "知识库" },
  { key: "/todos", icon: <CheckSquareOutlined />, label: "待办清单" },
  { key: "/schedule", icon: <CalendarOutlined />, label: "日程管理" },
  { key: "/settings", icon: <SettingOutlined />, label: "设置" },
];

export function AppLayout() {
  const navigate = useNavigate();
  const location = useLocation();

  return (
    <Layout style={{ minHeight: "100%" }}>
      <Layout.Sider theme="light" width={200} style={{ borderRight: "1px solid #f0f0f0" }}>
        <div style={{ padding: "20px 16px 8px", fontWeight: 700, fontSize: 18 }}>
          极客矩阵
          <div style={{ fontSize: 12, fontWeight: 400, color: "#999" }}>个人知识工作台</div>
        </div>
        <Menu
          mode="inline"
          selectedKeys={[location.pathname]}
          items={ITEMS}
          onClick={({ key }) => navigate(key)}
          style={{ borderInlineEnd: "none" }}
        />
      </Layout.Sider>
      <Layout.Content style={{ padding: 20, overflow: "auto" }}>
        <Outlet />
      </Layout.Content>
    </Layout>
  );
}
