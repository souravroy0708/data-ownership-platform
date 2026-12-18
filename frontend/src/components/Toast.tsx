import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

type Tone = "success" | "danger" | "info";
interface ToastItem {
  id: number;
  text: string;
  tone: Tone;
}

const ToastCtx = createContext<(text: string, tone?: Tone) => void>(() => undefined);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const push = useCallback((text: string, tone: Tone = "success") => {
    const id = Date.now() + Math.random();
    setItems((xs) => [...xs, { id, text, tone }]);
    window.setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 4500);
  }, []);
  const icon = { success: "bi-check-circle-fill text-success", danger: "bi-x-circle-fill text-danger", info: "bi-info-circle-fill text-info" };
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toast-stack" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className="toast show align-items-center border-0 shadow" role="status">
            <div className="d-flex align-items-start gap-2 p-3">
              <i className={`bi ${icon[t.tone]} mt-1`} />
              <div className="flex-grow-1">{t.text}</div>
              <button
                className="btn-close"
                aria-label="Close"
                onClick={() => setItems((xs) => xs.filter((x) => x.id !== t.id))}
              />
            </div>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);
