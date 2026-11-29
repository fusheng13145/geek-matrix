import { useState } from "react";
import { App, Button, Card, Form, Input, Space, Spin, Switch, Table, Tag, Typography } from "antd";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getSystemStatus, listSettings, pluginStats, updateSettings } from "../api";
import type { PluginConfig, PluginStats, SystemStatus } from "../api/types";

const TYPE_COLORS: Record<string, string> = { source: "blue", ai: "purple", tool: "green" };
const SECRET_KEYS = new Set(["api_key", "secret", "token"]);

function isSecret(key: string) {
  return SECRET_KEYS.has(key.toLowerCase());
}

export default function Settings() {
  const { message } = App.useApp();
  const qc = useQueryClient();
  const [drafts, setDrafts] = useState<Record<string, Record<string, unknown>>>({});

  const { data: system } = useQuery({ queryKey: ["systemStatus"], queryFn: getSystemStatus, refetchInterval: 30000 });
  const { data: plugins = [], isLoading } = useQuery({ queryKey: ["settings"], queryFn: listSettings });
  const { data: stats = [] } = useQuery({ queryKey: ["pluginStats"], queryFn: pluginStats, refetchInterval: 30000 });

  const updateMut = useMutation({
    mutationFn: ({ pluginId, body }: { pluginId: string; body: { enabled?: boolean; config?: Record<string, unknown> } }) =>
      updateSettings(pluginId, body),
    onSuccess: () => {
      message.success("配置已保存并热生效");
      qc.invalidateQueries({ queryKey: ["settings"] });
    },
  });

  function toggleEnabled(p: PluginConfig, enabled: boolean) {
    updateMut.mutate({ pluginId: p.plugin_id, body: { enabled } });
  }

  function saveConfig(p: PluginConfig) {
    const draft = drafts[p.plugin_id];
    if (!draft) return;
    updateMut.mutate({ pluginId: p.plugin_id, body: { config: draft } });
  }

  function setField(p: PluginConfig, key: string, value: unknown) {
    setDrafts((prev) => ({
      ...prev,
      [p.plugin_id]: { ...(prev[p.plugin_id] ?? p.config), [key]: value },
    }));
  }

  return (
    <div style={{ maxWidth: 780 }}>
      <Typography.Title level={3} style={{ marginTop: 0 }}>
        设置
      </Typography.Title>

      <Card title="系统状态" size="small" style={{ marginBottom: 16 }}>
        {system ? (
          <Space direction="vertical">
            <span>
              FFmpeg：<Tag color={system.ffmpeg_available ? "green" : "red"}>{system.ffmpeg_available ? "可用" : "未检测到"}</Tag>
            </span>
            <span>
              大模型：
              <Tag color={system.llm_connected ? "green" : "orange"}>{system.llm_connected ? "已连接" : "未连接"}</Tag>
              <Typography.Text code>{system.llm_model}</Typography.Text>
              <Typography.Text type="secondary" style={{ marginLeft: 8, fontSize: 12 }}>
                {system.llm_base_url}
              </Typography.Text>
            </span>
            <span>
              语音转写模型：<Typography.Text code>{system.whisper_model_size}</Typography.Text>
            </span>
            <span>
              存储目录：<Typography.Text code style={{ fontSize: 12 }}>{system.storage_dir}</Typography.Text>
            </span>
          </Space>
        ) : (
          <Spin />
        )}
      </Card>

      <Typography.Title level={4}>插件调用统计</Typography.Title>
      <Card size="small" style={{ marginBottom: 16 }}>
        {stats.length === 0 ? (
          <Typography.Text type="secondary">暂无调用记录（导入/解析一次后即可看到统计）</Typography.Text>
        ) : (
          <Table<PluginStats>
            size="small"
            rowKey="plugin_id"
            pagination={false}
            dataSource={stats}
            columns={[
              { title: "插件", dataIndex: "plugin_id", key: "plugin_id" },
              { title: "调用次数", dataIndex: "calls", key: "calls", width: 100 },
              {
                title: "成功率",
                dataIndex: "success_rate",
                key: "success_rate",
                width: 100,
                render: (v: number) => (
                  <Tag color={v >= 0.9 ? "green" : v >= 0.5 ? "orange" : "red"}>{Math.round(v * 100)}%</Tag>
                ),
              },
              { title: "平均耗时", dataIndex: "avg_ms", key: "avg_ms", width: 110,
                render: (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(1)}s` : `${v}ms`) },
              {
                title: "最近错误",
                dataIndex: "last_error",
                key: "last_error",
                ellipsis: true,
                render: (v: string) => (v ? <Typography.Text type="danger" style={{ fontSize: 12 }}>{v}</Typography.Text> : "-"),
              },
            ]}
          />
        )}
      </Card>

      <Typography.Title level={4}>插件配置</Typography.Title>
      <Typography.Paragraph type="secondary" style={{ fontSize: 12 }}>
        修改保存后即时生效（热更新），无需重启服务。API 密钥仅在本地数据库中存储。
      </Typography.Paragraph>

      {plugins.map((p) => {
        const draft = drafts[p.plugin_id] ?? p.config;
        const dirty = drafts[p.plugin_id] !== undefined;
        return (
          <Card
            key={p.plugin_id}
            size="small"
            style={{ marginBottom: 12 }}
            title={
              <Space>
                <span>{p.name}</span>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>{p.plugin_id}</Typography.Text>
                <Tag color={TYPE_COLORS[p.plugin_type] ?? "default"}>{p.plugin_type}</Tag>
              </Space>
            }
            extra={
              <Space>
                <Switch
                  checked={p.enabled}
                  checkedChildren="启用"
                  unCheckedChildren="停用"
                  onChange={(v) => toggleEnabled(p, v)}
                />
                {dirty && (
                  <Button size="small" type="primary" onClick={() => saveConfig(p)} loading={updateMut.isPending}>
                    保存
                  </Button>
                )}
              </Space>
            }
          >
            <Form layout="vertical" style={{ maxWidth: 560 }}>
              {Object.entries(draft).map(([key, value]) => (
                <Form.Item key={key} label={key} style={{ marginBottom: 10 }}>
                  {typeof value === "boolean" ? (
                    <Switch checked={value} onChange={(v) => setField(p, key, v)} />
                  ) : (
                    <Input
                      size="small"
                      type={isSecret(key) ? "password" : "text"}
                      value={String(value ?? "")}
                      onChange={(e) => {
                        const raw = e.target.value;
                        // 数字字段自动转换
                        const v =
                          typeof p.config[key] === "number" && raw !== "" && !Number.isNaN(Number(raw))
                            ? Number(raw)
                            : raw;
                        setField(p, key, v);
                      }}
                    />
                  )}
                </Form.Item>
              ))}
            </Form>
          </Card>
        );
      })}
    </div>
  );
}
