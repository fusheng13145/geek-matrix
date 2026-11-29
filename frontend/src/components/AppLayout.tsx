import { Layout, Menu } from "antd";
import {
  CalendarOutlined,
  CheckSquareOutlined,
  DatabaseOutlined,
  DownloadOutlined,
  HomeOutlined,
  AppstoreOutlined,
  SettingOutlined,
} from "@ant-design/icons";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useState } from "react";
import { Button } from "antd";
import { MoonOutlined, SunOutlined } from "@ant-design/icons";
import { useThemeMode } from "../theme";
import { CommandPalette } from "./CommandPalette";

const ITEMS = [
  { key: "/", icon: <HomeOutlined />, label: "工作台" },
  { key: "/parsing", icon: <DownloadOutlined />, label: "视频解析" },
  { key: "/knowledge", icon: <DatabaseOutlined />, label: "知识库" },
  { key: "/projects", icon: <AppstoreOutlined />, label: "项目管理" },
  { key: "/todos", icon: <CheckSquareOutlined />, label: "待办清单" },
  { key: "/schedule", icon: <CalendarOutlined />, label: "日程管理" },
  { key: "/settings", icon: <SettingOutlined />, label: "设置" },
];

export function AppLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const { mode, toggle } = useThemeMode();

  // Ctrl+K 全局命令面板
  useState(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  });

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
        <div style={{ position: "absolute", bottom: 44, width: "100%", textAlign: "center" }}>
          <Button
            type="text"
            size="small"
            icon={mode === "dark" ? <SunOutlined /> : <MoonOutlined />}
            onClick={toggle}
          >
            {mode === "dark" ? "浅色模式" : "深色模式"}
          </Button>
        </div>
      </Layout.Sider>
      <Layout.Content style={{ padding: "22px 28px", overflow: "auto" }}>
        <div className="page">
          <Outlet />
        </div>
      </Layout.Content>
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} onNavigate={navigate} />
    </Layout>
  );
}
