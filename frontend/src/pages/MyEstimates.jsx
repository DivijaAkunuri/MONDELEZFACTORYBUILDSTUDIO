
import React from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import {
    Eye,
    Trash2,
    RefreshCw,
    X,
    Download,
    MapPin,
    Building2,
    CalendarDays,
    Ruler,
    DollarSign,
} from "lucide-react";

import Sidebar from "@/components/estimator/Sidebar";
import { Button } from "@/components/ui/button";

import {
    getSavedEstimates,
    getSavedEstimate,
    deleteSavedEstimate,
} from "@/lib/api";

/* ---------------------------------------------------------
   FORMAT HELPERS
--------------------------------------------------------- */

function formatMoney(value) {
    const amount = Number(value);

    if (!Number.isFinite(amount)) return "—";

    return new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: 0,
    }).format(amount);
}

function formatNumber(value, digits = 2) {
    const amount = Number(value);

    if (!Number.isFinite(amount)) return "—";

    return new Intl.NumberFormat("en-US", {
        maximumFractionDigits: digits,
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

function formatLabel(value) {
    return String(value)
        .replace(/_/g, " ")
        .replace(/([a-z])([A-Z])/g, "$1 $2")
        .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatValue(value) {
    if (value === null || value === undefined || value === "") {
        return "—";
    }

    if (typeof value === "boolean") {
        return value ? "Yes" : "No";
    }

    if (typeof value === "number") {
        return formatNumber(value);
    }

    if (Array.isArray(value)) {
        return value.length ? value.join(", ") : "—";
    }

    if (typeof value === "object") {
        return "Available in detailed report";
    }

    return String(value);
}

/* ---------------------------------------------------------
   REUSABLE DISPLAY COMPONENTS
--------------------------------------------------------- */

function DetailCard({ label, value, icon: Icon }) {
    return (
        <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center gap-2 text-xs text-slate-500">
                {Icon && <Icon className="h-4 w-4" />}
                {label}
            </div>

            <p className="mt-2 text-sm font-semibold text-slate-900 break-words">
                {value || "—"}
            </p>
        </div>
    );
}

function Section({ title, children }) {
    return (
        <section className="rounded-lg border border-slate-200 bg-white p-5">
            <h3 className="mb-4 text-sm font-semibold text-slate-900">
                {title}
            </h3>

            {children}
        </section>
    );
}

function DetailRow({ label, value }) {
    return (
        <div className="flex flex-col gap-1 border-b border-slate-100 py-3 last:border-b-0 sm:flex-row sm:items-center sm:justify-between">
            <span className="text-xs text-slate-500">
                {label}
            </span>

            <span className="text-sm font-medium text-slate-800 sm:text-right">
                {formatValue(value)}
            </span>
        </div>
    );
}

/* ---------------------------------------------------------
   MAIN PAGE
--------------------------------------------------------- */

export default function MyEstimates() {
    const navigate = useNavigate();

    const [estimates, setEstimates] = React.useState([]);
    const [loading, setLoading] = React.useState(true);
    const [selected, setSelected] = React.useState(null);

    const [openingId, setOpeningId] = React.useState(null);
    const [exportingId, setExportingId] = React.useState(null);
    const [deletingId, setDeletingId] = React.useState(null);

    /* -------------------------------------------------------
       LOAD SAVED ESTIMATES
    ------------------------------------------------------- */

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
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    /* -------------------------------------------------------
       REVIEW ESTIMATE
    ------------------------------------------------------- */

    async function openEstimate(id) {
        setOpeningId(id);

        try {
            const data = await getSavedEstimate(id);

            if (!data?.inputs || !data?.result) {
                throw new Error("Saved estimate data is incomplete.");
            }

            setSelected(data);
        } catch (error) {
            toast.error(
                error?.response?.data?.detail ||
                error?.message ||
                "Could not open this saved estimate."
            );
        } finally {
            setOpeningId(null);
        }
    }

    /* -------------------------------------------------------
       EXPORT PDF
    ------------------------------------------------------- */

    async function exportEstimate(id) {
        setExportingId(id);

        try {
            // Retrieve the complete saved estimate from MongoDB.
            const data = await getSavedEstimate(id);

            if (!data?.inputs || !data?.result) {
                throw new Error("Saved estimate data is incomplete.");
            }

            // Use the existing Reports & Export page.
            // That page generates the PDF using html2pdf.js.
            navigate("/reports", {
                state: {
                    inputs: data.inputs,
                    result: data.result,
                    currency: "USD",
                    autoPrint: true,
                },
            });
        } catch (error) {
            toast.error(
                error?.response?.data?.detail ||
                error?.message ||
                "Could not generate the PDF."
            );
        } finally {
            setExportingId(null);
        }
    }

    /* -------------------------------------------------------
       DELETE ESTIMATE
    ------------------------------------------------------- */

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

    /* -------------------------------------------------------
       SELECTED ESTIMATE DATA
    ------------------------------------------------------- */

    const selectedInputs = selected?.inputs || {};
    const selectedResult = selected?.result || {};
    const selectedTotals = selectedResult?.totals || {};

    const projectLocation = [
        selectedInputs.location_city,
        selectedInputs.location_country,
    ]
        .filter(Boolean)
        .join(", ");

    const builtUpArea =
        Number(selectedInputs.length_m || 0) *
        Number(selectedInputs.width_m || 0) *
        Number(selectedInputs.num_floors || 0);

    const projectInputFields = [
        ["Project Name", selectedInputs.project_name],
        ["Project Type", selectedInputs.project_type],
        ["Building Type", selectedInputs.building_type],
        ["City", selectedInputs.location_city],
        ["Country", selectedInputs.location_country],
        ["Number of Floors", selectedInputs.num_floors],
        ["Building Length (m)", selectedInputs.length_m],
        ["Building Width (m)", selectedInputs.width_m],
        ["Built-up Area (m²)", builtUpArea || null],
        ["Plot Area (m²)", selectedInputs.plot_area_sqm],
        ["Structural System", selectedInputs.structural_system],
        ["Soil Type", selectedInputs.soil_type],
    ].filter(([, value]) => value !== undefined && value !== null && value !== "");

    const totalCost =
        selectedTotals.total_project_cost ??
        selectedResult.total_project_cost;

    const costBreakdown = Object.entries(selectedTotals).filter(
        ([key, value]) =>
            key !== "total_project_cost" &&
            value !== null &&
            value !== undefined &&
            typeof value !== "object"
    );

    const boqRows = Array.isArray(selectedResult.boq)
        ? selectedResult.boq
        : Array.isArray(selectedResult.bill_of_quantities)
            ? selectedResult.bill_of_quantities
            : [];

    /* -------------------------------------------------------
       PAGE UI
    ------------------------------------------------------- */

    return (
        <div className="flex h-screen w-full overflow-hidden bg-slate-50">
            <Sidebar
                activeKey="saved-estimates"
                result={null}
                inputs={{
                    project_name: "My Estimates",
                    user_name: "",
                }}
                activeProject={{
                    name: "My Estimates",
                    location: "",
                    builtUp: "—",
                    plot: "—",
                    lastSaved: "—",
                }}
            />

            <div className="flex min-w-0 flex-1 flex-col overflow-hidden">

                {/* HEADER */}

                <header className="flex h-16 flex-shrink-0 items-center justify-between border-b border-slate-200 bg-white px-5">
                    <div>
                        <h1 className="text-base font-bold text-slate-900">
                            My Estimates
                        </h1>

                        <p className="mt-0.5 text-xs text-slate-500">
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
                            className={`mr-1.5 h-3.5 w-3.5 ${loading ? "animate-spin" : ""
                                }`}
                        />
                        Refresh
                    </Button>
                </header>

                {/* MAIN CONTENT */}

                <main className="flex-1 space-y-5 overflow-y-auto p-5">

                    {/* REVIEW PANEL */}

                    {selected && (
                        <div className="space-y-5">

                            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
                                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                                    <div>
                                        <h2 className="text-lg font-bold text-slate-900">
                                            {selectedInputs.project_name || "Unnamed Project"}
                                        </h2>

                                        <p className="mt-1 text-xs text-slate-500">
                                            Saved on {formatDate(selected.created_at)}
                                        </p>
                                    </div>

                                    <Button
                                        variant="outline"
                                        size="sm"
                                        onClick={() => setSelected(null)}
                                    >
                                        <X className="mr-1.5 h-3.5 w-3.5" />
                                        Close Review
                                    </Button>
                                </div>

                                <div className="mt-5 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
                                    <DetailCard
                                        label="Total Project Cost"
                                        value={formatMoney(totalCost)}
                                        icon={DollarSign}
                                    />

                                    <DetailCard
                                        label="Project Location"
                                        value={projectLocation || "—"}
                                        icon={MapPin}
                                    />

                                    <DetailCard
                                        label="Project Type"
                                        value={selectedInputs.project_type || "—"}
                                        icon={Building2}
                                    />

                                    <DetailCard
                                        label="Built-up Area"
                                        value={
                                            builtUpArea > 0
                                                ? `${formatNumber(builtUpArea)} m²`
                                                : "—"
                                        }
                                        icon={Ruler}
                                    />
                                </div>
                            </section>

                            {/* PROJECT INPUTS */}

                            <Section title="Project Information">
                                <div className="grid grid-cols-1 gap-x-8 md:grid-cols-2">
                                    {projectInputFields.map(([label, value]) => (
                                        <DetailRow
                                            key={label}
                                            label={label}
                                            value={value}
                                        />
                                    ))}
                                </div>
                            </Section>

                            {/* COST SUMMARY */}

                            <Section title="Estimate Cost Summary">
                                <div className="mb-3 rounded-md bg-slate-50 p-4">
                                    <p className="text-xs text-slate-500">
                                        Total Project Cost
                                    </p>

                                    <p className="mt-1 text-2xl font-bold text-slate-900">
                                        {formatMoney(totalCost)}
                                    </p>
                                </div>

                                {costBreakdown.length > 0 ? (
                                    <div>
                                        {costBreakdown.map(([key, value]) => (
                                            <DetailRow
                                                key={key}
                                                label={formatLabel(key)}
                                                value={formatMoney(value)}
                                            />
                                        ))}
                                    </div>
                                ) : (
                                    <p className="text-sm text-slate-500">
                                        Detailed cost breakdown is available in the PDF report.
                                    </p>
                                )}
                            </Section>

                            {/* BILL OF QUANTITIES */}

                            {boqRows.length > 0 && (
                                <Section title="Bill of Quantities">
                                    <div className="overflow-x-auto">
                                        <table className="w-full min-w-[600px] text-left text-sm">
                                            <thead>
                                                <tr className="border-b border-slate-200 bg-slate-50">
                                                    <th className="px-3 py-3 text-xs font-semibold text-slate-600">
                                                        Description
                                                    </th>
                                                    <th className="px-3 py-3 text-right text-xs font-semibold text-slate-600">
                                                        Quantity
                                                    </th>
                                                    <th className="px-3 py-3 text-right text-xs font-semibold text-slate-600">
                                                        Unit
                                                    </th>
                                                    <th className="px-3 py-3 text-right text-xs font-semibold text-slate-600">
                                                        Amount
                                                    </th>
                                                </tr>
                                            </thead>

                                            <tbody>
                                                {boqRows.map((item, index) => (
                                                    <tr
                                                        key={item.id || item.code || index}
                                                        className="border-b border-slate-100"
                                                    >
                                                        <td className="px-3 py-3 text-slate-800">
                                                            {item.activity || "—"}
                                                        </td>

                                                        <td className="px-3 py-3 text-right text-slate-700">
                                                            {formatNumber(
                                                                item.quantity ?? item.qty
                                                            )}
                                                        </td>

                                                        <td className="px-3 py-3 text-right text-slate-700">
                                                            {item.unit || "—"}
                                                        </td>

                                                        <td className="px-3 py-3 text-right font-medium text-slate-900">
                                                            {formatMoney(
                                                                item.amount ??
                                                                item.total ??
                                                                item.total_cost
                                                            )}
                                                        </td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>
                                </Section>
                            )}

                            {/* PDF ACTION */}

                            <div className="flex justify-end">
                                <Button
                                    onClick={() => exportEstimate(selected.id)}
                                    disabled={exportingId === selected.id}
                                >
                                    <Download className="mr-2 h-4 w-4" />

                                    {exportingId === selected.id
                                        ? "Preparing PDF..."
                                        : "Export PDF"}
                                </Button>
                            </div>
                        </div>
                    )}

                    {/* LOADING */}

                    {loading ? (
                        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-600">
                            Loading saved estimates...
                        </div>
                    ) : estimates.length === 0 ? (
                        /* EMPTY STATE */

                        <div className="rounded-lg border border-slate-200 bg-white p-6">
                            <h2 className="text-sm font-semibold text-slate-800">
                                No saved estimates yet
                            </h2>

                            <p className="mt-2 text-sm text-slate-600">
                                Calculate an estimate and click Save to Estimates to store it here.
                            </p>
                        </div>
                    ) : (
                        /* SAVED ESTIMATES LIST */

                        <div className="space-y-3">
                            {estimates.map((estimate) => (
                                <article
                                    key={estimate.id}
                                    className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
                                >
                                    <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">

                                        <div className="min-w-0">
                                            <h2 className="truncate text-sm font-semibold text-slate-900">
                                                {estimate.project_name || "Unnamed Project"}
                                            </h2>

                                            <p className="mt-1 flex items-center gap-1 text-xs text-slate-500">
                                                <MapPin className="h-3.5 w-3.5" />
                                                {[estimate.city, estimate.country]
                                                    .filter(Boolean)
                                                    .join(", ") || "Location not available"}
                                            </p>

                                            <p className="mt-1 flex items-center gap-1 text-xs text-slate-500">
                                                <CalendarDays className="h-3.5 w-3.5" />
                                                Saved {formatDate(estimate.created_at)}
                                            </p>

                                            <p className="mt-2 text-base font-bold text-slate-900">
                                                {formatMoney(estimate.total)}
                                            </p>
                                        </div>

                                        <div className="flex flex-wrap items-center gap-2">

                                            {/* REVIEW */}

                                            <Button
                                                variant="outline"
                                                size="sm"
                                                onClick={() => openEstimate(estimate.id)}
                                                disabled={openingId === estimate.id}
                                            >
                                                <Eye className="mr-1.5 h-3.5 w-3.5" />

                                                {openingId === estimate.id
                                                    ? "Opening..."
                                                    : "Review"}
                                            </Button>

                                            {/* EXPORT PDF */}

                                            <Button
                                                variant="outline"
                                                size="sm"
                                                onClick={() => exportEstimate(estimate.id)}
                                                disabled={exportingId === estimate.id}
                                            >
                                                <Download className="mr-1.5 h-3.5 w-3.5" />

                                                {exportingId === estimate.id
                                                    ? "Preparing..."
                                                    : "Export PDF"}
                                            </Button>

                                            {/* DELETE */}

                                            <Button
                                                variant="outline"
                                                size="sm"
                                                onClick={() => removeEstimate(estimate.id)}
                                                disabled={deletingId === estimate.id}
                                            >
                                                <Trash2 className="mr-1.5 h-3.5 w-3.5" />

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
