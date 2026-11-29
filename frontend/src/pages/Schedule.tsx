import { useMemo, useState, type ReactNode } from "react";
import {
  Badge,
  Button,
  Card,
  Checkbox,
  DatePicker,
  Form,
  Input,
  Modal,
  Popconfirm,
  Space,
  Tag,
  Typography,
} from "antd";
import { DeleteOutlined, PlusOutlined } from "@ant-design/icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dayjs, { Dayjs } from "dayjs";
import { createEvent, deleteEvent, icsUrl, listEvents, updateEvent } from "../api";
import type { Event } from "../api/types";

export default function Schedule() {
  const qc = useQueryClient();
  const [month, setMonth] = useState<Dayjs>(dayjs());
  const [selectedDate, setSelectedDate] = useState<Dayjs>(dayjs());
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Event | null>(null);
  const [form] = Form.useForm();

  const range = useMemo(
    () => ({
      start: month.startOf("month").startOf("day").toISOString(),
      end: month.endOf("month").endOf("day").toISOString(),
    }),
    [month],
  );

  const { data: events = [], isLoading } = useQuery({
    queryKey: ["events", range.start, range.end],
    queryFn: () => listEvents(range),
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["events"] });

  const createMut = useMutation({ mutationFn: createEvent, onSuccess: () => { setModalOpen(false); invalidate(); } });
  const updateMut = useMutation({ mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => updateEvent(id, body), onSuccess: () => { setModalOpen(false); invalidate(); } });
  const deleteMut = useMutation({ mutationFn: deleteEvent, onSuccess: invalidate });

  const byDate = useMemo(() => {
    const map = new Map<string, Event[]>();
    for (const e of events) {
      const key = dayjs(e.start_at).format("YYYY-MM-DD");
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(e);
    }
    return map;
  }, [events]);

  const selectedEvents = byDate.get(selectedDate.format("YYYY-MM-DD")) ?? [];

  function openCreate(date: Dayjs) {
    setEditing(null);
    form.setFieldsValue({
      title: "",
      all_day: false,
      start_at: date.hour(9).minute(0),
      end_at: date.hour(10).minute(0),
    });
    setModalOpen(true);
  }

  function openEdit(e: Event) {
    setEditing(e);
    form.setFieldsValue({
      title: e.title,
      all_day: e.all_day,
      start_at: dayjs(e.start_at),
      end_at: e.end_at ? dayjs(e.end_at) : undefined,
    });
    setModalOpen(true);
  }

  async function submit(values: { title: string; all_day: boolean; start_at: Dayjs; end_at?: Dayjs }) {
    const body = {
      title: values.title,
      all_day: !!values.all_day,
      start_at: values.start_at.toISOString(),
      end_at: values.end_at ? values.end_at.toISOString() : null,
    };
    if (editing) {
      await updateMut.mutateAsync({ id: editing.id, body });
    } else {
      await createMut.mutateAsync(body);
    }
  }

  function dateCellRender(date: Dayjs) {
    const list = byDate.get(date.format("YYYY-MM-DD")) ?? [];
    if (list.length === 0) return null;
    return (
      <div onClick={(ev) => ev.stopPropagation()}>
        {list.slice(0, 3).map((e) => (
          <Badge
            key={e.id}
            status={e.source === "parse" ? "warning" : "processing"}
            text={<span style={{ fontSize: 12 }}>{e.all_day ? e.title : `${dayjs(e.start_at).format("HH:mm")} ${e.title}`}</span>}
          />
        ))}
        {list.length > 3 && <span style={{ fontSize: 12, color: "#999" }}>…共 {list.length} 项</span>}
      </div>
    );
  }

  return (
    <div>
      <div style={{ marginBottom: 14 }}>
        <div className="page-title">日程管理</div>
        <div className="page-subtitle">月视图一览，支持 .ics 订阅到系统日历</div>
      </div>

      <div style={{ display: "flex", gap: 16, alignItems: "flex-start" }}>
        <Card
          size="small"
          style={{ flex: 1, minWidth: 0 }}
          title={
            <Space>
              <Button onClick={() => setMonth(month.subtract(1, "month"))}>{"<"}</Button>
              <span>{month.format("YYYY年MM月")}</span>
              <Button onClick={() => setMonth(month.add(1, "month"))}>{">"}</Button>
              <Button
                type="link"
                onClick={() => {
                  setMonth(dayjs());
                  setSelectedDate(dayjs());
                }}
              >
                今天
              </Button>
              <Typography.Link href={icsUrl()} download="geek-matrix.ics" style={{ fontSize: 12 }}>
                订阅 / 导出 .ics
              </Typography.Link>
            </Space>
          }
          loading={isLoading}
        >
          <CalendarGrid month={month} selected={selectedDate} onSelect={setSelectedDate} cellRender={dateCellRender} />
        </Card>

        <Card
          size="small"
          style={{ width: 320 }}
          title={`${selectedDate.format("MM月DD日 dddd")} 的日程`}
          extra={
            <Button type="primary" size="small" icon={<PlusOutlined />} onClick={() => openCreate(selectedDate)}>
              新增
            </Button>
          }
        >
          {selectedEvents.length === 0 && <Typography.Text type="secondary">当天暂无日程</Typography.Text>}
          {selectedEvents.map((e) => (
            <div key={e.id} style={{ display: "flex", alignItems: "center", padding: "8px 0", borderBottom: "1px solid #f0f0f0" }}>
              <div style={{ flex: 1 }}>
                <div>
                  {e.title}
                  {e.source === "parse" && <Tag style={{ marginLeft: 6 }} color="purple">解析</Tag>}
                </div>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {e.all_day ? "全天" : `${dayjs(e.start_at).format("HH:mm")}${e.end_at ? ` - ${dayjs(e.end_at).format("HH:mm")}` : ""}`}
                </Typography.Text>
              </div>
              <Space>
                <Button size="small" type="text" onClick={() => openEdit(e)}>
                  编辑
                </Button>
                <Popconfirm title="确认删除？" onConfirm={() => deleteMut.mutate(e.id)}>
                  <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                </Popconfirm>
              </Space>
            </div>
          ))}
        </Card>
      </div>

      <Modal
        title={editing ? "编辑日程" : "新增日程"}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => form.submit()}
        destroyOnClose
      >
        <Form form={form} layout="vertical" onFinish={submit}>
          <Form.Item name="title" label="标题" rules={[{ required: true, message: "请输入标题" }]}>
            <Input placeholder="日程标题" />
          </Form.Item>
          <Form.Item name="all_day" valuePropName="checked" label="">
            <Checkbox>全天事件</Checkbox>
          </Form.Item>
          <Form.Item name="start_at" label="开始时间" rules={[{ required: true, message: "请选择开始时间" }]}>
            <DatePicker showTime style={{ width: "100%" }} format="YYYY-MM-DD HH:mm" />
          </Form.Item>
          <Form.Item name="end_at" label="结束时间">
            <DatePicker showTime style={{ width: "100%" }} format="YYYY-MM-DD HH:mm" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

/** 轻量月历网格（AntD Calendar 单元格渲染控制更自由） */
function CalendarGrid({
  month,
  selected,
  onSelect,
  cellRender,
}: {
  month: Dayjs;
  selected: Dayjs;
  onSelect: (d: Dayjs) => void;
  cellRender: (d: Dayjs) => ReactNode;
}) {
  const firstDay = month.startOf("month");
  const daysInMonth = month.daysInMonth();
  const lead = (firstDay.day() + 6) % 7; // 周一开头

  const cells: (Dayjs | null)[] = [];
  for (let i = 0; i < lead; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(month.date(d));
  while (cells.length % 7 !== 0) cells.push(null);

  const today = dayjs().format("YYYY-MM-DD");

  return (
    <div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(7,1fr)", fontSize: 12, color: "#999", textAlign: "center", marginBottom: 4 }}>
        {["一", "二", "三", "四", "五", "六", "日"].map((w) => (
          <div key={w}>{w}</div>
        ))}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(7,1fr)", gap: 4 }}>
        {cells.map((d, i) => {
          if (!d) return <div key={i} />;
          const key = d.format("YYYY-MM-DD");
          const isToday = key === today;
          const isSelected = key === selected.format("YYYY-MM-DD");
          return (
            <div
              key={i}
              onClick={() => onSelect(d)}
              style={{
                minHeight: 84,
                padding: 4,
                borderRadius: 6,
                cursor: "pointer",
                background: isSelected ? "#e6ebff" : "#fafafa",
                border: isToday ? "1.5px solid #4f6ef2" : "1px solid transparent",
              }}
            >
              <div style={{ fontSize: 12, fontWeight: isToday ? 700 : 400 }}>{d.date()}</div>
              {cellRender(d)}
            </div>
          );
        })}
      </div>
    </div>
  );
}
