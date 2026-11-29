/** 习惯打卡卡：今日勾选、连续天数、快捷新建（🔥 连击激励）。 */

import { Button, Card, Empty, Input, List, Tag } from "antd";
import { DeleteOutlined, FireOutlined, PlusOutlined } from "@ant-design/icons";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createHabit, deleteHabit, listHabits, toggleHabit } from "../api";

export function HabitsCard() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [adding, setAdding] = useState(false);

  const { data: habits = [] } = useQuery({ queryKey: ["habits"], queryFn: listHabits });

  const toggleMut = useMutation({
    mutationFn: ({ id }: { id: string }) => toggleHabit(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["habits"] }),
  });
  const createMut = useMutation({
    mutationFn: () => createHabit(name.trim()),
    onSuccess: () => {
      setName("");
      setAdding(false);
      qc.invalidateQueries({ queryKey: ["habits"] });
    },
  });
  const deleteMut = useMutation({
    mutationFn: deleteHabit,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["habits"] }),
  });

  const doneCount = habits.filter((h) => h.today_checked).length;

  return (
    <Card
      title={`习惯打卡 · ${doneCount}/${habits.length}`}
      size="small"
      className="gm-card"
      extra={
        <Button size="small" icon={<PlusOutlined />} onClick={() => setAdding(!adding)}>
          新建
        </Button>
      }
    >
      {habits.length === 0 && !adding && (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="添加每日习惯，坚持打卡" />
      )}
      {adding && (
        <Input
          size="small"
          placeholder="习惯名称，如：每日阅读"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onPressEnter={() => name.trim() && createMut.mutate()}
          suffix={
            <a onClick={() => name.trim() && createMut.mutate()}>确定</a>
          }
          style={{ marginBottom: 8 }}
        />
      )}
      <List
        size="small"
        dataSource={habits}
        renderItem={(h) => (
          <List.Item
            actions={[
              <a
                key="del"
                style={{ color: "#cf1322" }}
                onClick={(e) => {
                  e.preventDefault();
                  deleteMut.mutate(h.id);
                }}
              >
                <DeleteOutlined />
              </a>,
            ]}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, width: "100%" }}>
              <span style={{ fontSize: 16 }}>{h.icon}</span>
              <span style={{ flex: 1 }}>{h.name}</span>
              {h.streak > 0 && (
                <Tag color="orange" style={{ marginInlineEnd: 0 }}>
                  <FireOutlined /> {h.streak} 天
                </Tag>
              )}
              <Button
                size="small"
                type={h.today_checked ? "primary" : "default"}
                onClick={() => toggleMut.mutate({ id: h.id })}
              >
                {h.today_checked ? "已打卡" : "打卡"}
              </Button>
            </div>
          </List.Item>
        )}
      />
    </Card>
  );
}
