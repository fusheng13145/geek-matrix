import React from "react";
import ReactDOM from "react-dom/client";
import { ConfigProvider, App as AntApp, theme } from "antd";
import zhCN from "antd/locale/zh_CN";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import dayjs from "dayjs";
import "dayjs/locale/zh-cn";
import App from "./App";
import { ThemeGate, useThemeMode } from "./theme";
import "./index.css";

dayjs.locale("zh-cn");

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false },
  },
});

function ThemedApp() {
  const { mode } = useThemeMode();
  const isDark = mode === "dark";

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm: isDark ? theme.darkAlgorithm : theme.defaultAlgorithm,
        token: {
          colorPrimary: "#4f6ef2",
          colorInfo: "#4f6ef2",
          borderRadius: 8,
          colorBgLayout: isDark ? "#141414" : "#f4f6fb",
          fontFamily:
            "-apple-system, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif",
          colorText: isDark ? "#e8e8e8" : "#2b2f3a",
        },
        components: {
          Card: {
            boxShadowTertiary: "0 1px 3px rgba(16,24,40,.06), 0 1px 2px rgba(16,24,40,.04)",
            borderRadiusLG: 12,
          },
          Menu: {
            itemSelectedBg: "#e8edff",
            itemSelectedColor: "#3b5bdb",
            itemBorderRadius: 8,
            itemMarginInline: 10,
          },
          Table: { headerBg: isDark ? "#1f1f1f" : "#f7f8fc" },
        },
      }}
    >
      <AntApp>
        <App />
      </AntApp>
    </ConfigProvider>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeGate>
        <ThemedApp />
      </ThemeGate>
    </QueryClientProvider>
  </React.StrictMode>,
);
