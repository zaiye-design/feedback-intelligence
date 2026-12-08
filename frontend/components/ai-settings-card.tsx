"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  PlugZap,
  Save,
  Trash2,
  XCircle,
} from "lucide-react";

import { clientApi } from "@/lib/client-api";
import type { AIConfig, AIConfigTestResult } from "@/lib/types";

import { Card, CardHeader } from "./ui";

const DEEPSEEK = {
  provider: "openai_compat",
  base_url: "https://api.deepseek.com",
  model: "deepseek-flash",
};

function sourceLabel(config: AIConfig): string {
  if (config.is_mock) return "环境变量 · Mock 模拟模式";
  if (config.source === "database") return "网页保存的配置（优先于环境变量）";
  if (config.source === "environment") return "环境变量配置";
  return "尚未配置";
}

function formatTestTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("zh-CN", { hour12: false });
}

export function AISettingsCard({ config }: { config: AIConfig | null }) {
  const router = useRouter();
  const [form, setForm] = useState({
    provider: config?.provider ?? "openai_compat",
    base_url: config?.base_url ?? DEEPSEEK.base_url,
    model: config?.model ?? DEEPSEEK.model,
    timeout_seconds: String(config?.timeout_seconds ?? 60),
    max_retries: String(config?.max_retries ?? 2),
  });
  const [apiKey, setApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<AIConfigTestResult | null>(null);

  if (!config) {
    return (
      <Card>
        <CardHeader title="AI 模型服务" description="模型配置" />
        <div className="px-5 py-4 text-[12.5px] text-slate-400">
          无法读取模型配置，请确认后端服务是否可用。
        </div>
      </Card>
    );
  }

  const databaseSource = config.source === "database";
  const configured = config.configured && !config.is_mock;

  function update<K extends keyof typeof form>(key: K, value: string) {
    setForm((current) => ({ ...current, [key]: value }));
    setNotice(null);
    setError(null);
  }

  function applyDeepSeek() {
    setForm({
      provider: DEEPSEEK.provider,
      base_url: DEEPSEEK.base_url,
      model: DEEPSEEK.model,
      timeout_seconds: form.timeout_seconds,
      max_retries: form.max_retries,
    });
    setNotice("已填入 DeepSeek 预设，请输入 API Key 后保存。");
    setError(null);
  }

  async function save() {
    setSaving(true);
    setError(null);
    setNotice(null);
    setTestResult(null);
    try {
      const timeout = Number(form.timeout_seconds);
      const retries = Number(form.max_retries);
      if (!Number.isFinite(timeout) || timeout < 1 || timeout > 600) {
        throw new Error("超时时间需在 1–600 秒之间");
      }
      if (!Number.isInteger(retries) || retries < 0 || retries > 5) {
        throw new Error("最大重试次数需在 0–5 之间");
      }
      const saved = await clientApi.saveConfig({
        provider: "openai_compat",
        base_url: form.base_url.trim(),
        model: form.model.trim(),
        api_key: apiKey.trim() || undefined,
        timeout_seconds: timeout,
        max_retries: retries,
      });
      setApiKey("");
      setShowKey(false);
      setNotice(
        saved.has_api_key
          ? `已保存：${saved.model}（${saved.base_url}），密钥已加密存储。`
          : "配置已保存，但尚未设置 API Key。",
      );
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  async function test() {
    setTesting(true);
    setError(null);
    setTestResult(null);
    try {
      const result = await clientApi.testConnection();
      setTestResult(result);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "连接测试失败");
    } finally {
      setTesting(false);
    }
  }

  async function clear() {
    if (!window.confirm("确定清除网页保存的模型配置吗？清除后将回退到环境变量配置（或 Mock 模式）。")) {
      return;
    }
    setClearing(true);
    setError(null);
    setNotice(null);
    setTestResult(null);
    try {
      await clientApi.clearConfig();
      setApiKey("");
      setNotice("已清除网页配置，当前回退到环境变量 / Mock 模式。");
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "清除失败");
    } finally {
      setClearing(false);
    }
  }

  return (
    <Card>
      <CardHeader
        title="AI 模型服务"
        description="在浏览器中配置 DeepSeek 或任意 OpenAI 兼容接口，保存后立即生效，无需重启后端。"
        action={
          <button
            type="button"
            onClick={() => void test()}
            disabled={testing || !config.configured}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {testing ? <Loader2 size={13} className="animate-spin" /> : <PlugZap size={13} />}
            测试连接
          </button>
        }
      />

      <div className="px-5 py-4">
        <div className="flex flex-wrap items-center gap-2">
          {config.is_mock ? (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-[12px] font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
              <AlertTriangle size={13} /> Mock 模拟模式（未连接真实模型）
            </span>
          ) : configured ? (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-[12px] font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200">
              <CheckCircle2 size={13} /> 已配置模型服务
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-[12px] font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
              <AlertTriangle size={13} /> 尚未配置模型服务
            </span>
          )}
          <span className="text-[11.5px] text-slate-500">{sourceLabel(config)}</span>
        </div>

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div>
            <label className="text-[12px] font-medium text-slate-600" htmlFor="ai-provider">
              模型服务商
            </label>
            <select
              id="ai-provider"
              value={form.provider}
              onChange={(event) => update("provider", event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-[13px] text-slate-800 focus:border-slate-400 focus:outline-none"
            >
              <option value="openai_compat">OpenAI 兼容接口（含 DeepSeek）</option>
            </select>
            <button
              type="button"
              onClick={applyDeepSeek}
              className="mt-1.5 text-[11.5px] font-medium text-slate-600 underline-offset-2 hover:text-slate-900 hover:underline"
            >
              填入 DeepSeek 预设（deepseek-flash）
            </button>
          </div>

          <div>
            <label className="text-[12px] font-medium text-slate-600" htmlFor="ai-model">
              模型名称
            </label>
            <input
              id="ai-model"
              value={form.model}
              onChange={(event) => update("model", event.target.value)}
              placeholder="deepseek-flash"
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-[13px] text-slate-800 focus:border-slate-400 focus:outline-none"
            />
          </div>

          <div className="lg:col-span-2">
            <label className="text-[12px] font-medium text-slate-600" htmlFor="ai-base-url">
              API Base URL
            </label>
            <input
              id="ai-base-url"
              value={form.base_url}
              onChange={(event) => update("base_url", event.target.value)}
              placeholder="https://api.deepseek.com"
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-[12.5px] text-slate-800 focus:border-slate-400 focus:outline-none"
            />
          </div>

          <div className="lg:col-span-2">
            <label className="text-[12px] font-medium text-slate-600" htmlFor="ai-api-key">
              API Key
            </label>
            <div className="mt-1 flex items-center gap-2">
              <div className="relative flex-1">
                <input
                  id="ai-api-key"
                  type={showKey ? "text" : "password"}
                  value={apiKey}
                  onChange={(event) => setApiKey(event.target.value)}
                  autoComplete="off"
                  placeholder={
                    config.has_api_key
                      ? `已设置：${config.api_key_masked}（留空则保持不变）`
                      : "sk-..."
                  }
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 pr-10 font-mono text-[12.5px] text-slate-800 focus:border-slate-400 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowKey((value) => !value)}
                  aria-label={showKey ? "隐藏密钥" : "显示密钥"}
                  className="absolute inset-y-0 right-0 flex w-9 items-center justify-center text-slate-400 hover:text-slate-700"
                >
                  {showKey ? <EyeOff size={14} /> : <Eye size={14} />}
                </button>
              </div>
            </div>
            <p className="mt-1 text-[11px] leading-5 text-slate-400">
              密钥只提交给后端，经 Windows DPAPI 加密后存储；页面刷新后仅显示掩码，输入框保存后会被清空。
            </p>
          </div>

          <div>
            <label className="text-[12px] font-medium text-slate-600" htmlFor="ai-timeout">
              超时时间（秒）
            </label>
            <input
              id="ai-timeout"
              inputMode="numeric"
              value={form.timeout_seconds}
              onChange={(event) => update("timeout_seconds", event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-[13px] text-slate-800 focus:border-slate-400 focus:outline-none"
            />
          </div>

          <div>
            <label className="text-[12px] font-medium text-slate-600" htmlFor="ai-retries">
              最大重试次数
            </label>
            <input
              id="ai-retries"
              inputMode="numeric"
              value={form.max_retries}
              onChange={(event) => update("max_retries", event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-[13px] text-slate-800 focus:border-slate-400 focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void save()}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-[12.5px] font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
            保存配置
          </button>
          <button
            type="button"
            onClick={() => void clear()}
            disabled={clearing || !databaseSource}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-[12px] font-medium text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {clearing ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
            清除配置
          </button>
          {databaseSource ? (
            <span className="text-[11px] text-slate-400">
              当前生效：网页配置（数据库）· {config.model}
            </span>
          ) : null}
        </div>

        {notice ? (
          <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-[12px] text-emerald-800">
            {notice}
          </div>
        ) : null}
        {error ? (
          <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[12px] text-red-700">
            {error}
          </div>
        ) : null}

        <dl className="mt-4 divide-y divide-slate-100 border-t border-slate-100">
          {[
            ["当前服务商", config.provider],
            ["当前模型", config.model],
            ["接口地址", config.base_url],
            ["API Key", config.has_api_key ? config.api_key_masked : "未设置"],
            ["密钥加密方式", config.storage === "dpapi" ? "Windows DPAPI" : config.storage || "—"],
            ["环境变量配置", config.env_configured ? "存在" : "无"],
            ["最后测试", config.last_test_at ? formatTestTime(config.last_test_at) : "尚未测试"],
          ].map(([label, value]) => (
            <div key={label} className="flex items-center justify-between gap-6 py-2.5">
              <dt className="text-[12px] text-slate-500">{label}</dt>
              <dd className="max-w-[62%] truncate text-right text-[12px] font-medium text-slate-800">
                {value}
              </dd>
            </div>
          ))}
        </dl>

        {config.last_test_stale ? (
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-[12px] text-amber-800">
            <AlertTriangle size={14} className="mt-0.5 shrink-0" />
            模型或接口地址已变更，上次连接测试结果已失效，请重新测试。
          </div>
        ) : null}

        {config.last_test_ok != null && !config.last_test_stale ? (
          <div
            className={`mt-3 flex items-start gap-2 rounded-lg border px-3 py-2.5 text-[12px] ${
              config.last_test_ok
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-red-200 bg-red-50 text-red-700"
            }`}
          >
            {config.last_test_ok ? (
              <CheckCircle2 size={14} className="mt-0.5 shrink-0" />
            ) : (
              <XCircle size={14} className="mt-0.5 shrink-0" />
            )}
            <div>
              <p>上次连接测试{config.last_test_ok ? "成功" : "失败"}：{config.last_test_message}</p>
              <p className="mt-0.5 text-[11px] opacity-80">
                {config.last_test_model ?? config.model}
                {config.last_test_latency_ms != null ? ` · ${config.last_test_latency_ms} ms` : ""}
                {config.last_test_at ? ` · ${formatTestTime(config.last_test_at)}` : ""}
              </p>
            </div>
          </div>
        ) : null}

        {testResult ? (
          <div
            className={`mt-3 flex items-start gap-2 rounded-lg border px-3 py-2.5 text-[12px] ${
              testResult.ok
                ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                : "border-red-200 bg-red-50 text-red-700"
            }`}
          >
            {testResult.ok ? (
              <CheckCircle2 size={14} className="mt-0.5 shrink-0" />
            ) : (
              <XCircle size={14} className="mt-0.5 shrink-0" />
            )}
            <div>
              <p>{testResult.message}</p>
              <p className="mt-0.5 text-[11px] opacity-80">
                {testResult.provider} · {testResult.model}
                {testResult.latency_ms != null ? ` · ${testResult.latency_ms} ms` : ""}
                {testResult.error_code ? ` · ${testResult.error_code}` : ""}
                {testResult.tested_at ? ` · ${formatTestTime(testResult.tested_at)}` : ""}
              </p>
            </div>
          </div>
        ) : null}

        <p className="mt-3 text-[11px] leading-5 text-slate-400">
          保存后立即生效，后续分析会使用新配置，无需重启后端；连接测试只在你点击按钮时执行，不会自动消耗额度。页面与接口均不会返回完整 API Key。
        </p>
      </div>
    </Card>
  );
}
