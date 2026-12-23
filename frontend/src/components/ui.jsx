import { FiCheck, FiMusic, FiUploadCloud, FiX } from "react-icons/fi";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { api, fmtBytes, fmtTime, uploadAsset } from "../api.js";
import { useI18n } from "../i18n.jsx";

// ---------------------------------------------------------------- toasts
const ToastCtx = createContext(() => {});
/** Errors stay until they are closed; other messages leave after 4 seconds, but not while the pointer or the focus is on them. */
function Toast({ item, onClose }) {
  const { t } = useI18n();
  const [held, setHeld] = useState(false);
  const error = item.kind === "error";
  useEffect(() => {
    if (error || held) return undefined;
    const timer = setTimeout(() => onClose(item.id), 4000);
    return () => clearTimeout(timer);
  }, [error, held, item.id, onClose]);
  return (
    <div
      className={`toast ${item.kind}`}
      role={error ? "alert" : undefined}
      onMouseEnter={() => setHeld(true)}
      onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
    >
      <span>{item.text}</span>
      <button type="button" className="ghost small icon" aria-label={t("close")} onClick={() => onClose(item.id)}>
        <FiX aria-hidden="true" />
      </button>
    </div>
  );
}

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const close = useCallback((id) => setItems((x) => x.filter((i) => i.id !== id)), []);
  const push = useCallback((text, kind = "info") => {
    const id = Math.random().toString(36).slice(2);
    // the same message again replaces the old one, and at most four are kept: errors do not leave by themselves
    setItems((x) => [...x.filter((i) => i.text !== text || i.kind !== kind), { id, text, kind }].slice(-4));
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((i) => (
          <Toast key={i.id} item={i} onClose={close} />
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);

// ---------------------------------------------------------------- basics
export function Field({ label, hint, children, inline }) {
  return (
    <label className={inline ? "field inline" : "field"}>
      <span className="label">{label}</span>
      {children}
      {hint && <small className="hint">{hint}</small>}
    </label>
  );
}

export function Select({ value, onChange, options, ...rest }) {
  const { w } = useI18n();
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} {...rest}>
      {options.map((o) =>
        typeof o === "string" ? (
          <option key={o} value={o}>
            {w(o)}
          </option>
        ) : (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ),
      )}
    </select>
  );
}

export function Toggle({ checked, onChange, label }) {
  return (
    <label className="toggle">
      <input
        type="checkbox"
        checked={!!checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{label}</span>
    </label>
  );
}

export function Progress({ value, label }) {
  return (
    <div
      className="progress"
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
    >
      <div style={{ transform: `scaleX(${Math.min(100, Math.max(2, value || 0)) / 100})` }} />
    </div>
  );
}

export function StatusChip({ status }) {
  const { t } = useI18n();
  return <span className={`chip ${status}`}>{t(status)}</span>;
}

export function Empty({ children, action }) {
  return (
    <div className="empty">
      <p>{children}</p>
      {action}
    </div>
  );
}

export function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return (
    <div className="error-box" role="alert">
      {String(error.message || error)}
    </div>
  );
}

const FOCUSABLE = 'a[href],button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),video[controls],audio[controls],[tabindex]:not([tabindex="-1"])';
const openModals = []; // the last one is on top: only that one reacts to the keyboard

export function Modal({ title, onClose, children, wide }) {
  const { t } = useI18n();
  const ref = useRef(null);
  const [opener] = useState(() => document.activeElement); // read before autoFocus moves the focus
  const close = useRef(onClose);
  close.current = onClose;
  // Runs once per dialog. It must not depend on onClose: that is a new function on every keystroke, and focusing again stops the typing.
  useEffect(() => {
    const box = ref.current;
    openModals.push(box);
    const onKey = (e) => {
      if (openModals.at(-1) !== box) return;
      if (e.key === "Escape") close.current();
      if (e.key !== "Tab") return;
      const all = [...box.querySelectorAll(FOCUSABLE)].filter((x) => x.getClientRects().length);
      const at = document.activeElement;
      const inside = box.contains(at) && at !== box;
      const next = e.shiftKey ? (!inside || at === all[0]) && all.at(-1) : (!box.contains(at) || at === all.at(-1)) && all[0];
      if (next) {
        e.preventDefault();
        next.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    if (!box.contains(document.activeElement)) box.focus();
    return () => {
      window.removeEventListener("keydown", onKey);
      openModals.splice(openModals.indexOf(box), 1);
      if (opener?.isConnected) opener.focus?.({ preventScroll: true });
    };
  }, [opener]);
  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className={`modal ${wide ? "wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        ref={ref}
      >
        <header>
          <h2>{title}</h2>
          <button className="ghost" onClick={onClose} aria-label={t("close")}>
            <FiX aria-hidden="true" />
          </button>
        </header>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- uploads & media
export function Uploader({
  accept,
  kind = "",
  multiple = true,
  onUploaded,
  compact,
}) {
  const { t } = useI18n();
  const toast = useToast();
  const [busy, setBusy] = useState([]);
  const [over, setOver] = useState(false);
  const [license, setLicense] = useState("user-owned");
  const inputRef = useRef(null);
  // files finish one after another: each result must reach the callback of the current render, not of the first one
  const done = useRef(onUploaded);
  done.current = onUploaded;

  async function handle(files) {
    const list = Array.from(files || []);
    for (const f of list) {
      const id = Math.random().toString(36).slice(2);
      setBusy((b) => [...b, { id, name: f.name, p: 0 }]);
      try {
        const asset = await uploadAsset(f, {
          kind,
          license,
          onProgress: (p) =>
            setBusy((b) => b.map((x) => (x.id === id ? { ...x, p } : x))),
        });
        done.current?.(asset);
      } catch (e) {
        toast(`${f.name}: ${e.message}`, "error");
      } finally {
        setBusy((b) => b.filter((x) => x.id !== id));
      }
    }
  }

  return (
    <div className={`uploader ${compact ? "compact" : ""}`}>
      <div
        className={`dropzone ${over ? "over" : ""}`}
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget) && setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          handle(e.dataTransfer.files);
        }}
      >
        <span><FiUploadCloud aria-hidden="true" /> {t("drop_here")}</span>
        <input
          ref={inputRef}
          type="file"
          hidden
          accept={accept}
          multiple={multiple}
          onChange={(e) => {
            handle(e.target.files);
            e.target.value = "";
          }}
        />
      </div>
      {!compact && (
        <Field label={t("license")} inline>
          <Select
            value={license}
            onChange={setLicense}
            options={[
              { value: "user-owned", label: t("lic_own") },
              { value: "CC0", label: t("lic_cc0") },
              { value: "CC-BY 4.0", label: t("lic_ccby") },
              { value: "licensed", label: t("lic_licensed") },
            ]}
          />
        </Field>
      )}
      {busy.map((b) => (
        <div key={b.id} className="upload-row">
          <span>
            {t("uploading")} {b.name}
          </span>
          <Progress value={Math.round(b.p * 100)} />
        </div>
      ))}
    </div>
  );
}

export function AssetThumb({ asset, selected, onClick, small }) {
  const label = `${asset.original_name} (${asset.kind})`;
  return (
    <button
      type="button"
      className={`thumb ${selected ? "selected" : ""} ${small ? "small" : ""}`}
      onClick={onClick}
      title={label}
      aria-pressed={!!selected}
      aria-label={label}
    >
      {asset.kind === "audio" ? (
        <span className="audio-icon" aria-hidden="true"><FiMusic /></span>
      ) : (
        <img src={`/api/assets/${asset.id}/thumbnail`} alt="" loading="lazy" />
      )}
      <span className="thumb-meta">
        {asset.kind === "image"
          ? `${asset.width}×${asset.height}`
          : fmtTime(asset.duration)}
      </span>
      {selected && <span className="thumb-check" aria-hidden="true"><FiCheck /></span>}
    </button>
  );
}

/** Modal to pick assets of a kind from the library (with inline upload). */
export function AssetPicker({ kind, multiple, initial = [], onDone, onClose }) {
  const { t } = useI18n();
  const [assets, setAssets] = useState(null);
  const [sel, setSel] = useState(initial);
  const load = useCallback(
    () =>
      api(`/api/assets${kind ? `?kind=${kind}` : ""}`)
        .then(setAssets)
        .catch(() => setAssets([])),
    [kind],
  );
  useEffect(() => {
    load();
  }, [load]);
  const toggle = (id) =>
    setSel((s) =>
      multiple
        ? s.includes(id)
          ? s.filter((x) => x !== id)
          : [...s, id]
        : [id],
    );
  const accept =
    kind === "image"
      ? "image/jpeg,image/png,image/webp"
      : kind === "video"
        ? "video/*"
        : kind === "audio"
          ? "audio/*"
          : "image/*,video/*,audio/*";
  return (
    <Modal title={t("choose_media")} onClose={onClose} wide>
      <Uploader
        accept={accept}
        kind={kind || ""}
        onUploaded={(a) => {
          load();
          setSel((s) => (multiple ? [...s, a.id] : [a.id]));
        }}
      />
      <div className="thumb-grid">
        {assets === null ? (
          <Spinner />
        ) : assets.length === 0 ? (
          <Empty>{t("no_media")}</Empty>
        ) : (
          assets.map((a) => (
            <AssetThumb
              key={a.id}
              asset={a}
              selected={sel.includes(a.id)}
              onClick={() => toggle(a.id)}
            />
          ))
        )}
      </div>
      <footer className="row end">
        {multiple && (
          <span className="muted">
            {sel.length} {t("selected")}
          </span>
        )}
        <button className="ghost" onClick={onClose}>
          {t("cancel")}
        </button>
        <button onClick={() => onDone(sel)} disabled={!sel.length}>
          {t("save")}
        </button>
      </footer>
    </Modal>
  );
}

export function useAssets(kind) {
  const [assets, setAssets] = useState([]);
  const reload = useCallback(
    () =>
      api(`/api/assets${kind ? `?kind=${kind}` : ""}`)
        .then(setAssets)
        .catch(() => {}),
    [kind],
  );
  useEffect(() => {
    reload();
  }, [reload]);
  const byId = Object.fromEntries(assets.map((a) => [a.id, a]));
  return { assets, byId, reload };
}

export { fmtBytes };
