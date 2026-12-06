import {
  Brush,
  Dices,
  Expand,
  Eye,
  Loader2,
  Square,
  Wand2,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { MaskEditor } from "@/components/workspace/MaskEditor";
import { Field } from "@/components/workspace/UpscalePanel";
import type { Asset, ModelInfo, RuntimeInfo } from "@/lib/api";
import { useBackend } from "@/lib/backend";
import type { LoadedImage } from "@/lib/media";

interface InpaintPanelProps {
  mode: "inpaint" | "outpaint";
  image: LoadedImage | null;
  onOpenResult: (input: Asset, output: Asset) => void;
  onGoToEngines: () => void;
}

const SIDES = [
  { id: "top", label: "Topo" },
  { id: "bottom", label: "Base" },
  { id: "left", label: "Esquerda" },
  { id: "right", label: "Direita" },
] as const;
type Side = (typeof SIDES)[number]["id"];

const textarea =
  "w-full resize-none rounded-md border border-line bg-elevated px-2 py-1.5 text-xs text-fg outline-none placeholder:text-subtle focus:border-accent";

/** Inpainting (área pintada) e outpainting (expansão das bordas) com SDXL Inpainting — tarefas reais na GPU. */
export function InpaintPanel({
  mode,
  image,
  onOpenResult,
  onGoToEngines,
}: InpaintPanelProps) {
  const { api, jobs, enginesVersion } = useBackend();
  const [model, setModel] = useState<ModelInfo | null | undefined>(undefined);
  const [rt, setRt] = useState<RuntimeInfo | null>(null);
  const [prompt, setPrompt] = useState("");
  const [negative, setNegative] = useState("");
  const [mask, setMask] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [expand, setExpand] = useState<Record<Side, number>>({
    top: 0,
    bottom: 0,
    left: 0,
    right: 256,
  });
  const [strength, setStrength] = useState(99);
  const [steps, setSteps] = useState(30);
  const [randomSeed, setRandomSeed] = useState(true);
  const [seed, setSeed] = useState(0);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const opened = useRef<string | null>(null);

  useEffect(() => {
    if (!api) return;
    Promise.all([api.models(), api.runtime()])
      .then(([m, r]) => {
        setModel(
          m.models.find((x) => x.id === "sdxl-inpaint-0.1" && x.installed) ??
            null,
        );
        setRt(r);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [api, enginesVersion]);

  // nova imagem → descarta a máscara anterior
  const imageKey = image?.url;
  useEffect(() => setMask(null), [imageKey]);

  const job = useMemo(
    () => jobs.find((j) => j.id === jobId) ?? null,
    [jobs, jobId],
  );
  const running = job && (job.status === "queued" || job.status === "running");
  const assetId =
    image?.library?.state === "saved" ? image.library.assetId : null;
  const outW = image ? image.width + expand.left + expand.right : 0;
  const outH = image ? image.height + expand.top + expand.bottom : 0;
  const hasExpand = expand.top + expand.bottom + expand.left + expand.right > 0;

  const openResult = async () => {
    if (!api || !job?.output_asset_id || !job.input_asset_id) return;
    const [input, out] = await Promise.all([
      api.getAsset(job.input_asset_id),
      api.getAsset(job.output_asset_id),
    ]);
    onOpenResult(input, out);
  };
  useEffect(() => {
    if (job?.status !== "completed" || opened.current === job.id) return;
    opened.current = job.id;
    void openResult().catch((e) =>
      setError(e instanceof Error ? e.message : String(e)),
    );
  }, [job?.status, job?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const start = async () => {
    if (!api || !assetId || !model) return;
    setError(null);
    try {
      const params: Record<string, unknown> = {
        model: model.id,
        mode,
        prompt: prompt.trim(),
        negative_prompt: negative.trim(),
        steps,
        seed: randomSeed ? -1 : seed,
      };
      if (mode === "inpaint")
        Object.assign(params, { mask, strength: strength / 100 });
      else
        Object.assign(params, {
          expand_top: expand.top,
          expand_bottom: expand.bottom,
          expand_left: expand.left,
          expand_right: expand.right,
        });
      const j = await api.createJob("inpaint", assetId, params);
      setJobId(j.id);
      if (typeof j.params.seed === "number") setSeed(j.params.seed);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const title = mode === "inpaint" ? "Inpainting" : "Outpainting";
  const gate = (msg: string) => (
    <section className="space-y-2 text-xs">
      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">
        {title}
      </h3>
      <p className="text-muted">{msg}</p>
      <Button size="sm" variant="secondary" onClick={onGoToEngines}>
        Abrir AI Engine Manager
      </Button>
    </section>
  );
  if (!api) return gate("O servidor local ainda não está pronto.");
  if (model === undefined || !rt)
    return <Loader2 className="size-4 animate-spin text-subtle" />;
  if (!rt.ready)
    return gate("Instale o runtime PyTorch (CUDA) no AI Engine Manager.");
  if (rt.device !== "cuda")
    return gate(
      "Inpainting e outpainting requerem uma GPU NVIDIA com o runtime CUDA.",
    );
  if (!model)
    return gate(
      "Baixe o SDXL base e depois o SDXL Inpainting no AI Engine Manager (≈ 5,1 GB a mais).",
    );

  const ready = !!assetId && (mode === "inpaint" ? !!mask : hasExpand);

  return (
    <section className="space-y-4 text-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-muted">
          {title}
        </h3>
        <Badge tone="ok">GPU CUDA</Badge>
      </div>

      {mode === "inpaint" ? (
        <Field label={mask ? "Máscara pronta" : "Área a regenerar"}>
          <Button
            size="sm"
            variant="secondary"
            className="w-full"
            disabled={!image}
            onClick={() => setEditing(true)}
          >
            <Brush /> {mask ? "Editar máscara" : "Pintar área"}
          </Button>
        </Field>
      ) : (
        <Field label={`Expandir bordas (px) · resultado ${outW} × ${outH}`}>
          <div className="grid grid-cols-2 gap-2">
            {SIDES.map((s) => (
              <label key={s.id} className="space-y-1">
                <span className="text-subtle">
                  {s.label}: {expand[s.id]}
                </span>
                <input
                  type="range"
                  min={0}
                  max={1024}
                  step={64}
                  value={expand[s.id]}
                  onChange={(e) =>
                    setExpand((x) => ({ ...x, [s.id]: Number(e.target.value) }))
                  }
                  className="w-full accent-[var(--color-accent)]"
                />
              </label>
            ))}
          </div>
        </Field>
      )}

      <Field
        label={
          mode === "inpaint"
            ? "O que colocar na área (vazio = preencher com o entorno)"
            : "Descreva a cena (opcional)"
        }
      >
        <textarea
          rows={3}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          maxLength={2000}
          placeholder={
            mode === "inpaint"
              ? "ex.: um vaso de flores"
              : "ex.: paisagem com montanhas"
          }
          className={textarea}
        />
      </Field>
      <Field label="Prompt negativo">
        <textarea
          rows={2}
          value={negative}
          onChange={(e) => setNegative(e.target.value)}
          maxLength={2000}
          placeholder="O que evitar (opcional)"
          className={textarea}
        />
      </Field>
      {mode === "inpaint" && (
        <Field label={`Intensidade: ${strength}%`}>
          <input
            type="range"
            min={30}
            max={100}
            step={1}
            value={strength}
            onChange={(e) => setStrength(Number(e.target.value))}
            className="w-full accent-[var(--color-accent)]"
          />
          <p className="mt-1 text-subtle">
            Menos que 100% mantém parte do conteúdo original da área.
          </p>
        </Field>
      )}
      <Field label={`Passos: ${steps}`}>
        <input
          type="range"
          min={10}
          max={60}
          value={steps}
          onChange={(e) => setSteps(Number(e.target.value))}
          className="w-full accent-[var(--color-accent)]"
        />
      </Field>
      <Field label="Seed">
        <div className="flex items-center gap-2">
          <input
            type="number"
            min={0}
            max={4294967295}
            value={seed}
            disabled={randomSeed}
            onChange={(e) =>
              setSeed(
                Math.max(
                  0,
                  Math.min(4294967295, Math.floor(Number(e.target.value) || 0)),
                ),
              )
            }
            className="h-8 min-w-0 flex-1 rounded-md border border-line bg-elevated px-2 text-xs text-fg outline-none focus:border-accent disabled:opacity-50"
          />
          <Button
            size="sm"
            variant="toggle"
            data-active={randomSeed}
            onClick={() => setRandomSeed((v) => !v)}
          >
            <Dices /> Aleatória
          </Button>
        </div>
      </Field>

      {running ? (
        <div className="space-y-1.5">
          <div className="flex items-center gap-2 text-muted">
            <Loader2 className="size-3.5 animate-spin text-accent-soft" />
            <span className="flex-1 truncate">{job.message ?? "Na fila"}</span>
            <span className="tabular-nums">
              {Math.round(job.progress * 100)}%
            </span>
          </div>
          <div className="h-1 overflow-hidden rounded bg-hover">
            <div
              className="h-full bg-accent transition-all"
              style={{ width: `${job.progress * 100}%` }}
            />
          </div>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => api.cancelJob(job.id).catch(() => {})}
          >
            <Square /> Cancelar
          </Button>
        </div>
      ) : (
        <Button
          className="w-full"
          variant="primary"
          disabled={!ready}
          onClick={start}
        >
          {mode === "inpaint" ? <Wand2 /> : <Expand />}{" "}
          {mode === "inpaint" ? "Regenerar área" : "Expandir imagem"}
        </Button>
      )}
      {!image && <p className="text-subtle">Abra uma imagem para editar.</p>}
      {image && !assetId && (
        <p className="text-subtle">
          Aguardando a imagem ser salva na biblioteca…
        </p>
      )}
      {job?.status === "completed" && (
        <Button
          size="sm"
          variant="secondary"
          className="w-full"
          onClick={() => void openResult()}
        >
          <Eye /> Comparar antes / depois
        </Button>
      )}
      {job?.status === "failed" && (
        <p className="text-danger">Falhou: {job.error}</p>
      )}
      {error && <p className="text-danger">{error}</p>}
      <p className="text-[11px] leading-relaxed text-subtle">
        Modelo: SDXL Inpainting 0.1 — licença CreativeML Open RAIL++-M (uso
        comercial permitido, com restrições de uso). Fora da área, os pixels
        originais são mantidos.
      </p>

      {editing &&
        image &&
        createPortal(
          <MaskEditor
            image={image}
            initial={mask}
            onCancel={() => setEditing(false)}
            onDone={(m) => {
              setMask(m);
              setEditing(false);
            }}
          />,
          document.body,
        )}
    </section>
  );
}
