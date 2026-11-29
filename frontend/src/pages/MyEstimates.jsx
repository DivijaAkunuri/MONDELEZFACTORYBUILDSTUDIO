import React from "react";
import { toast } from "sonner";
import { Eye, Trash2, RefreshCw, X } from "lucide-react";

import Sidebar from "@/components/estimator/Sidebar";
import { Button } from "@/components/ui/button";
import {
  getSavedEstimates,
  getSavedEstimate,
  deleteSavedEstimate,
} from "@/lib/api";

function formatMoney(value) {
  const amount = Number(value);

  if (!Number.isFinite(amount)) return "—";

  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(amount);
}

function formatDate(value) {
  if (!value) return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return String(value);

  return date.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function MyEstimates() {
  const [estimates, setEstimates] = React.useState([]);
  const [loading, setLoading] = React.useState(true);
  const [selected, setSelected] = React.useState(null);
  const [openingId, setOpeningId] = React.useState(null);
  const [deletingId, setDeletingId] = React.useState(null);

  async function loadEstimates() {
    setLoading(true);

    try {
      const data = await getSavedEstimates();
      setEstimates(Array.isArray(data) ? data : []);
    } catch (error) {
      toast.error(
        error?.response?.data?.detail ||
          "Could not load saved estimates."
      );
    } finally {
      setLoading(false);
    }
  }

  React.useEffect(() => {
    loadEstimates();
  }, []);

  async function openEstimate(id) {
    setOpeningId(id);

    try {
      const data = await getSavedEstimate(id);
      setSelected(data);
    } catch (error) {
      toast.error(
        error?.response?.data?.detail ||
          "Could not open this saved estimate."
      );
    } finally {
      setOpeningId(null);
    }
  }

  async function removeEstimate(id) {
    const confirmed = window.confirm(
      "Delete this saved estimate? This cannot be undone."
    );

    if (!confirmed) return;

    setDeletingId(id);

    try {
      await deleteSavedEstimate(id);

      setEstimates((current) =>
        current.filter((estimate) => estimate.id !== id)
      );

      if (selected?.id === id) {
        setSelected(null);
      }

      toast.success("Saved estimate deleted.");
    } catch (error) {
      toast.error(
        error?.response?.data?.detail ||
          "Could not delete this estimate."
      );
    } finally {
      setDeletingId(null);
    }
  }

  const selectedInputs = selected?.inputs || {};
  const selectedResult = selected?.result || {};
  const selectedTotals = selectedResult?.totals || {};

  return (
    <div className="flex h-screen w-full overflow-hidden bg-slate-50">
      <Sidebar
        activeKey="saved-estimates"
        result={null}
        inputs={{ project_name: "My Estimates", user_name: "" }}
        activeProject={{
          name: "My Estimates",
          location: "",
          builtUp: "—",
          plot: "—",
          lastSaved: "—",
        }}
      />

      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-16 flex-shrink-0 flex items-center justify-between px-5 bg-white border-b border-slate-200">
          <div>
            <h1 className="text-base font-bold text-slate-900">
              My Estimates
            </h1>
            <p className="text-xs text-slate-500 mt-0.5">
              Saved estimates: {estimates.length} / 50
            </p>
          </div>

          <Button
            variant="outline"
            size="sm"
            onClick={loadEstimates}
            disabled={loading}
          >
            <RefreshCw
              className={`w-3.5 h-3.5 mr-1.5 ${
                loading ? "animate-spin" : ""
              }`}
            />
            Refresh
          </Button>
        </header>

        <main className="flex-1 overflow-y-auto p-5 space-y-5">
          {selected && (
            <section className="bg-white border border-slate-200 rounded-lg p-5 shadow-sm">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    {selectedInputs.project_name || "Unnamed Project"}
                  </h2>
                  <p className="text-xs text-slate-500 mt-1">
                    Saved {formatDate(selected.created_at)}
                  </p>
                </div>

                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setSelected(null)}
                >
                  <X className="w-3.5 h-3.5 mr-1.5" />
                  Close Review
                </Button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-5">
                <div className="rounded-md border border-slate-200 p-4">
                  <p className="text-xs text-slate-500">Total Project Cost</p>
                  <p className="text-xl font-bold text-slate-900 mt-1">
                    {formatMoney(selectedTotals.total_project_cost)}
                  </p>
                </div>

                <div className="rounded-md border border-slate-200 p-4">
                  <p className="text-xs text-slate-500">Project Location</p>
                  <p className="text-sm font-semibold text-slate-800 mt-1">
                    {[selectedInputs.location_city, selectedInputs.location_country]
                      .filter(Boolean)
                      .join(", ") || "—"}
                  </p>
                </div>

                <div className="rounded-md border border-slate-200 p-4">
                  <p className="text-xs text-slate-500">Project Type</p>
                  <p className="text-sm font-semibold text-slate-800 mt-1">
                    {selectedInputs.project_type || "—"}
                  </p>
                </div>
              </div>

              <div className="mt-5 space-y-3">
                <details className="border border-slate-200 rounded-md p-4">
                  <summary className="cursor-pointer text-sm font-semibold text-slate-800">
                    Saved Project Inputs
                  </summary>
                  <pre className="mt-3 overflow-x-auto whitespace-pre-wrap break-words text-xs text-slate-600">
                    {JSON.stringify(selectedInputs, null, 2)}
                  </pre>
                </details>

                <details className="border border-slate-200 rounded-md p-4">
                  <summary className="cursor-pointer text-sm font-semibold text-slate-800">
                    Saved Estimate Results
                  </summary>
                  <pre className="mt-3 overflow-x-auto whitespace-pre-wrap break-words text-xs text-slate-600">
                    {JSON.stringify(selectedResult, null, 2)}
                  </pre>
                </details>
              </div>
            </section>
          )}

          {loading ? (
            <div className="bg-white border border-slate-200 rounded-lg p-6 text-sm text-slate-600">
              Loading saved estimates...
            </div>
          ) : estimates.length === 0 ? (
            <div className="bg-white border border-slate-200 rounded-lg p-6">
              <h2 className="text-sm font-semibold text-slate-800">
                No saved estimates yet
              </h2>
              <p className="text-sm text-slate-600 mt-2">
                Calculate an estimate and click Save to Estimates to store it here.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {estimates.map((estimate) => (
                <article
                  key={estimate.id}
                  className="bg-white border border-slate-200 rounded-lg p-4 shadow-sm"
                >
                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                    <div className="min-w-0">
                      <h2 className="text-sm font-semibold text-slate-900 truncate">
                        {estimate.project_name || "Unnamed Project"}
                      </h2>
                      <p className="text-xs text-slate-500 mt-1">
                        Saved {formatDate(estimate.created_at)}
                      </p>
                      <p className="text-base font-bold text-slate-900 mt-2">
                        {formatMoney(estimate.total)}
                      </p>
                    </div>

                    <div className="flex items-center gap-2 flex-shrink-0">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => openEstimate(estimate.id)}
                        disabled={openingId === estimate.id}
                      >
                        <Eye className="w-3.5 h-3.5 mr-1.5" />
                        {openingId === estimate.id
                          ? "Opening..."
                          : "Review"}
                      </Button>

                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => removeEstimate(estimate.id)}
                        disabled={deletingId === estimate.id}
                      >
                        <Trash2 className="w-3.5 h-3.5 mr-1.5" />
                        {deletingId === estimate.id
                          ? "Deleting..."
                          : "Delete"}
                      </Button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}