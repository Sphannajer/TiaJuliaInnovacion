import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { formatDate } from "../../lib/dates";

type DailyForecastItem = {
  id: number;
  product_id: number;
  product_name: string;
  sku: string;
  fecha_objetivo: string;
  cantidad_prevista: number;
  unidades_a_revisar: number;
  probabilidad: null;
  modelo_version: string;
  advertencia: string;
};

type DailyForecastResponse = {
  status: "ok" | "insufficient_data";
  fecha_objetivo: string;
  modelo_version: string;
  message: string;
  items: DailyForecastItem[];
  omitted: { product_name: string; reason: string }[];
};

type Props = { compact?: boolean };

export function RidgeDailyPanel({ compact = false }: Props) {
  const queryClient = useQueryClient();
  const prediction = useQuery({
    queryKey: ["ai-daily-forecasts"],
    queryFn: () => api.get<DailyForecastResponse>("/forecasts/daily"),
    staleTime: 60_000,
  });
  const generate = useMutation({
    mutationFn: () => api.post<DailyForecastResponse>("/forecasts/daily/generate"),
    onSuccess: (data) => {
      queryClient.setQueryData(["ai-daily-forecasts"], data);
    },
  });

  const data = prediction.data;
  const items = compact ? (data?.items ?? []).slice(0, 3) : data?.items ?? [];

  return (
    <section className="card" aria-label="Predicción diaria de ventas mediante IA">
      <div className="flex-wrap-gap">
        <div>
          <h2 className={compact ? "card-title" : "card-title"}>Predicción IA de ventas</h2>
          <p className="text-aux text-secondary">Horizonte diario · modelo Ridge</p>
        </div>
        <button className="btn btn-secondary" disabled={generate.isPending} onClick={() => generate.mutate()}>
          {generate.isPending ? "Calculando…" : data?.items.length ? "Actualizar predicción" : "Generar predicción"}
        </button>
      </div>

      {prediction.isLoading && <p className="text-secondary mt-3">Consultando la última predicción…</p>}
      {prediction.isError && <p className="text-secondary mt-3" role="alert">{prediction.error.message}</p>}
      {generate.isError && <p className="text-secondary mt-3" role="alert">{generate.error.message}</p>}
      {data && <p className="text-secondary text-aux mt-3" role="status">{formatDate(data.fecha_objetivo)} · {data.message}</p>}

      {items.length > 0 && (
        <ul className="stock-list mt-3">
          {items.map((item) => (
            <li key={item.product_id} className="stock-item">
              <span className="stock-name">{item.product_name}</span>
              <span className="text-right">
                {item.cantidad_prevista.toFixed(2)} ventas previstas
                <span className="block text-aux text-secondary">{item.unidades_a_revisar} unidades para revisar</span>
              </span>
            </li>
          ))}
        </ul>
      )}

      {data?.omitted.length ? (
        <details className="mt-3">
          <summary>Productos no evaluados ({data.omitted.length})</summary>
          <ul className="mt-2">
            {data.omitted.map((item) => <li key={`${item.product_name}-${item.reason}`}>{item.product_name}: {item.reason}</li>)}
          </ul>
        </details>
      ) : null}

      <p className="text-aux text-secondary mt-3">
        Modelo entrenado con datos simulados. La salida es una estimación de ventas sin probabilidad calibrada; no calcula compras ni modifica el inventario.
      </p>
      {compact && <Link className="btn btn-secondary btn-block mt-3" to="/products?tab=prediccion-ia">Ver predicción completa</Link>}
      {!compact && data?.modelo_version && <p className="text-aux text-secondary mt-2">Versión: {data.modelo_version}</p>}
    </section>
  );
}
