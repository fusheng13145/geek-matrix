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
      <Layout.Sider theme="light" width={200} style={{ borderRight: "1px solid #eef0f6" }}>
        <div className="brand-block">
          <div className="brand-logo">GM</div>
          <div>
            <div className="brand-name" style={{ color: "#232842" }}>
              极客矩阵
            </div>
            <div className="brand-sub">个人知识工作台</div>
          </div>
        </div>
        <Menu
          mode="inline"
          selectedKeys={[location.pathname]}
          items={ITEMS}
          onClick={({ key }) => navigate(key)}
          style={{ borderInlineEnd: "none", paddingInline: 8 }}
        />
      </Layout.Sider>
      <Layout.Content style={{ padding: "22px 28px", overflow: "auto" }}>
        <div className="page">
          <Outlet />
        </div>
      </Layout.Content>
    </Layout>
  );
}
