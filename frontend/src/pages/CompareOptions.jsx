import React from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
    ArrowLeft,
    GitCompareArrows,
    MapPin,
    Loader2,
    FileSpreadsheet,
    FileDown,
} from "lucide-react";
import { toast } from "sonner";
import html2pdf from "html2pdf.js";
import * as XLSX from "xlsx";

import Sidebar from "@/components/estimator/Sidebar";
import {
    getReference,
    calculateFast,
    lookupLocation,
    getInsights,
} from "@/lib/api";
import { fmtMoney, fmtNumber } from "@/lib/format";

const inputClass =
    "mt-1.5 w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100";
const labelClass = "block text-sm font-medium text-slate-700";
const cardClass = "rounded-xl border border-slate-200 bg-white p-5 shadow-sm";

function readSavedInputs() {
    try {
        const saved = sessionStorage.getItem("estimator_inputs");
        return saved ? JSON.parse(saved) : {};
    } catch {
        return {};
    }
}

function getErrorMessage(error) {
    const detail =
        error?.response?.data?.detail ??
        error?.response?.data?.message ??
        error?.message;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
        return detail.map((item) => item.msg || "Invalid input").join(", ");
    }
    return "Unable to calculate costs. Check your backend connection.";
}

function displayValue(value) {
    if (value == null || value === "") return "—";
    if (Array.isArray(value)) return value.map(displayValue).join(", ");
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
}

function numeric(value) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
}

function formatInputLabel(key) {
    return String(key)
        .replace(/([A-Z])/g, " $1")
        .replace(/_/g, " ")
        .replace(/\b\w/g, (character) => character.toUpperCase());
}

function comparisonRows(listA = [], listB = [], keyFields = []) {
    const makeKey = (item, index) => {
        const values = keyFields.map((field) =>
            String(item?.[field] ?? "").trim().toLowerCase()
        );

        return values.some(Boolean)
            ? values.join("|")
            : `row-${index}`;
    };

    const groupRows = (list) => {
        const map = new Map();

        list.forEach((item, index) => {
            const key = makeKey(item, index);

            if (!map.has(key)) map.set(key, []);
            map.get(key).push(item);
        });

        return map;
    };

    const mapA = groupRows(listA);
    const mapB = groupRows(listB);

    const keys = [...new Set([...mapA.keys(), ...mapB.keys()])];

    return keys.flatMap((key) => {
        const rowsA = mapA.get(key) || [];
        const rowsB = mapB.get(key) || [];

        return Array.from(
            { length: Math.max(rowsA.length, rowsB.length) },
            (_, index) => {
                const a = rowsA[index] || {};
                const b = rowsB[index] || {};

                return {
                    key: `${key}-${index}`,
                    a,
                    b,
                    amountA: numeric(a.amount ?? a.value),
                    amountB: numeric(b.amount ?? b.value),
                    quantityA: numeric(a.quantity),
                    quantityB: numeric(b.quantity),
                    rateA: numeric(a.rate),
                    rateB: numeric(b.rate),
                };
            }
        );
    });
}

function DifferenceCell({ a, b, money = true }) {
    const difference = numeric(b) - numeric(a);
    const percentage =
        numeric(a) !== 0 ? (difference / numeric(a)) * 100 : null;
    const format = (value) =>
        money ? fmtMoney(value, "USD") : fmtNumber(value);

    return (
        <div className="min-w-[120px]">
            <div className="font-semibold text-slate-800">
                {format(difference)}
            </div>
            <div
                className={`text-xs ${difference > 0
                    ? "text-rose-600"
                    : difference < 0
                        ? "text-emerald-700"
                        : "text-slate-400"
                    }`}
            >
                {percentage == null
                    ? "—"
                    : `${percentage > 0 ? "+" : ""}${percentage.toFixed(2)}%`}
            </div>
        </div>
    );
}

function LocationCard({
    title,
    location,
    onChange,
    onFindLocation,
    regions,
    loading,
    findingLocation,
}) {
    const countries = Array.isArray(regions?.[location.region])
        ? regions[location.region]
        : [];

    return (
        <section className={cardClass}>
            <div className="mb-5 flex items-center gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
                    <MapPin size={20} />
                </div>
                <div>
                    <h2 className="text-lg font-semibold text-slate-900">
                        {title}
                    </h2>
                    <p className="mt-1 text-sm text-slate-500">
                        Enter a city and find its location details automatically.
                    </p>
                </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                    <label className={labelClass}>Region</label>
                    <select
                        className={inputClass}
                        value={location.region}
                        disabled={loading}
                        onChange={(event) =>
                            onChange({
                                ...location,
                                region: event.target.value,
                                country: "",
                                continent: "",
                                location_tier: "",
                            })
                        }
                    >
                        <option value="">Select region</option>
                        {Object.keys(regions || {})
                            .sort()
                            .map((region) => (
                                <option key={region} value={region}>
                                    {region}
                                </option>
                            ))}
                    </select>
                </div>

                <div>
                    <label className={labelClass}>Country</label>
                    <select
                        className={inputClass}
                        value={location.country}
                        disabled={!location.region || loading}
                        onChange={(event) =>
                            onChange({
                                ...location,
                                country: event.target.value,
                                continent: "",
                                location_tier: "",
                            })
                        }
                    >
                        <option value="">Select country</option>
                        {countries.map((country) => (
                            <option key={country} value={country}>
                                {country}
                            </option>
                        ))}
                    </select>
                </div>

                <div>
                    <label className={labelClass}>City</label>
                    <div className="flex flex-col gap-2 sm:flex-row">
                        <input
                            className={inputClass}
                            value={location.city}
                            placeholder="Enter city name"
                            onChange={(event) =>
                                onChange({
                                    ...location,
                                    city: event.target.value,
                                    continent: "",
                                    location_tier: "",
                                })
                            }
                        />
                        <button
                            type="button"
                            onClick={onFindLocation}
                            disabled={
                                !location.city.trim() ||
                                findingLocation ||
                                loading
                            }
                            className="mt-1.5 inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                            {findingLocation ? (
                                <>
                                    <Loader2
                                        size={15}
                                        className="animate-spin"
                                    />
                                    Finding...
                                </>
                            ) : (
                                "Find Location"
                            )}
                        </button>
                    </div>
                </div>
            </div>

            {(location.continent || location.location_tier) && (
                <div className="mt-4 flex flex-wrap gap-2 text-xs">
                    {location.continent && (
                        <span className="rounded-full bg-slate-100 px-3 py-1.5 text-slate-600">
                            Continent: {location.continent}
                        </span>
                    )}
                    {location.location_tier && (
                        <span className="rounded-full bg-slate-100 px-3 py-1.5 text-slate-600">
                            Location tier: {location.location_tier}
                        </span>
                    )}
                </div>
            )}
        </section>
    );
}

function SectionHeading({ title, description }) {
    return (
        <div className="mb-4">
            <h3 className="text-lg font-semibold text-slate-900">
                {title}
            </h3>
            {description && (
                <p className="mt-1 text-sm text-slate-500">
                    {description}
                </p>
            )}
        </div>
    );
}

function ComparisonTable({
    headers,
    rows,
    emptyMessage = "No data returned for this section.",
}) {
    return (
        <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="w-full min-w-[760px] text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                        {headers.map((header) => (
                            <th
                                key={header}
                                className="px-3 py-3 text-left font-semibold"
                            >
                                {header}
                            </th>
                        ))}
                    </tr>
                </thead>
                <tbody>
                    {rows.length ? (
                        rows.map((row, index) => (
                            <tr
                                key={row.key || index}
                                className="border-t border-slate-100 align-top"
                            >
                                {row.cells.map((cell, cellIndex) => (
                                    <td
                                        key={cellIndex}
                                        className="px-3 py-3 text-slate-700"
                                    >
                                        {cell}
                                    </td>
                                ))}
                            </tr>
                        ))
                    ) : (
                        <tr>
                            <td
                                colSpan={headers.length}
                                className="px-4 py-8 text-center text-slate-400"
                            >
                                {emptyMessage}
                            </td>
                        </tr>
                    )}
                </tbody>
            </table>
        </div>
    );
}

function InsightList({ title, items }) {
    return (
        <div className="rounded-lg border border-slate-200 p-4">
            <h4 className="font-semibold text-slate-800">{title}</h4>
            {items?.length ? (
                <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-slate-600">
                    {items.map((item, index) => (
                        <li key={index}>
                            {typeof item === "string"
                                ? item
                                : JSON.stringify(item)}
                        </li>
                    ))}
                </ul>
            ) : (
                <p className="mt-2 text-sm text-slate-400">
                    No items returned.
                </p>
            )}
        </div>
    );
}
export default function CompareOptions() {
    const navigate = useNavigate();
    const routeLocation = useLocation();
    const reportRef = React.useRef(null);

    const [reference, setReference] = React.useState(null);
    const [referenceLoading, setReferenceLoading] = React.useState(true);
    const [loading, setLoading] = React.useState(false);
    const [exportingPdf, setExportingPdf] = React.useState(false);
    const [comparison, setComparison] = React.useState(null);
    const [findingLocationA, setFindingLocationA] = React.useState(false);
    const [findingLocationB, setFindingLocationB] = React.useState(false);

    const [projectInputs] = React.useState(() => ({
        ...readSavedInputs(),
        ...(routeLocation.state?.inputs || {}),
    }));

    const [locationA, setLocationA] = React.useState(() => {
        const inputs = {
            ...readSavedInputs(),
            ...(routeLocation.state?.inputs || {}),
        };

        return {
            region: inputs.region || "",
            country: inputs.location_country || "",
            city: inputs.location_city || "",
            continent: inputs.continent || "",
            location_tier: inputs.location_tier || "",
        };
    });

    const [locationB, setLocationB] = React.useState({
        region: "",
        country: "",
        city: "",
        continent: "",
        location_tier: "",
    });

    React.useEffect(() => {
        let cancelled = false;

        async function loadReference() {
            try {
                const data = await getReference();

                if (!cancelled) {
                    setReference(data || {});
                }
            } catch (error) {
                console.error("Reference data loading failed:", error);

                if (!cancelled) {
                    toast.error("Could not load region and country options.");
                }
            } finally {
                if (!cancelled) {
                    setReferenceLoading(false);
                }
            }
        }

        loadReference();

        return () => {
            cancelled = true;
        };
    }, []);

    React.useEffect(() => {
        const passedInputs = routeLocation.state?.inputs;

        if (!passedInputs) return;

        setLocationA({
            region: passedInputs.region || "",
            country: passedInputs.location_country || "",
            city: passedInputs.location_city || "",
            continent: passedInputs.continent || "",
            location_tier: passedInputs.location_tier || "",
        });
    }, [routeLocation.state]);

    const regions = reference?.regions || {};

    async function findCityLocation(which) {
        const isA = which === "A";
        const selectedLocation = isA ? locationA : locationB;
        const setFinding = isA
            ? setFindingLocationA
            : setFindingLocationB;
        const setSelectedLocation = isA
            ? setLocationA
            : setLocationB;

        const city = selectedLocation.city.trim();

        if (!city) {
            toast.error(`Enter a city for Location ${which} first.`);
            return;
        }

        setFinding(true);

        try {
            const response = await lookupLocation(city);

            const matches = Array.isArray(response?.locations)
                ? response.locations
                : Array.isArray(response)
                    ? response
                    : [];

            if (!matches.length) {
                toast.error(`No matching location found for "${city}".`);
                return;
            }

            const match =
                matches.find(
                    (item) =>
                        String(item.city || item.name || "").toLowerCase() ===
                        city.toLowerCase()
                ) || matches[0];

            const country =
                match.country ||
                match.location_country ||
                match.country_name ||
                "";

            const cityName =
                match.city ||
                match.name ||
                match.location_city ||
                city;

            const candidateRegion =
                match.region || match.cost_region || "";

            const normalizedCountry = country.trim().toLowerCase();

            const regionForCountry =
                Object.entries(regions).find(([, countryList]) =>
                    Array.isArray(countryList) &&
                    countryList.some(
                        (item) =>
                            String(item).trim().toLowerCase() ===
                            normalizedCountry
                    )
                )?.[0] || "";

            const resolvedRegion =
                Object.prototype.hasOwnProperty.call(
                    regions,
                    candidateRegion
                )
                    ? candidateRegion
                    : regionForCountry || candidateRegion;

            if (!country || !resolvedRegion) {
                console.error(
                    "Location lookup returned incomplete location data:",
                    match
                );

                toast.error(
                    "The location was found, but its country or cost region could not be resolved."
                );
                return;
            }

            setSelectedLocation({
                ...selectedLocation,
                city: cityName,
                country,
                region: resolvedRegion,
                continent:
                    match.continent ||
                    match.location_continent ||
                    "",
                location_tier:
                    match.location_tier ||
                    match.tier ||
                    "",
            });

            setComparison(null);
        } catch (error) {
            console.error(
                `Location ${which} lookup failed:`,
                error
            );

            const detail =
                error?.response?.data?.detail ||
                error?.message ||
                "Could not find this city. Please try again.";

            toast.error(
                typeof detail === "string"
                    ? detail
                    : "Could not find this city."
            );
        } finally {
            setFinding(false);
        }
    }

    const builtUpArea =
        numeric(projectInputs.length_m) *
        numeric(projectInputs.width_m) *
        (numeric(projectInputs.num_floors) || 1);

    function makePayload(location) {
        // Preserve every original estimator field.
        // Only location-dependent fields are replaced.
        return {
            ...projectInputs,

            region: location.region,
            location_country: location.country,
            location_city: location.city.trim(),

            continent:
                location.continent ||
                projectInputs.continent ||
                "",

            location_tier:
                location.location_tier ||
                projectInputs.location_tier ||
                "",
        };
    }

    async function compareCosts() {
        if (
            !locationA.region ||
            !locationA.country ||
            !locationA.city.trim()
        ) {
            toast.error("Complete all fields for Location A.");
            return;
        }

        if (
            !locationB.region ||
            !locationB.country ||
            !locationB.city.trim()
        ) {
            toast.error("Complete all fields for Location B.");
            return;
        }

        if (
            locationA.city.trim().toLowerCase() ===
            locationB.city.trim().toLowerCase() &&
            locationA.country.trim().toLowerCase() ===
            locationB.country.trim().toLowerCase()
        ) {
            toast.error("Choose two different locations.");
            return;
        }

        if (
            numeric(projectInputs.length_m) <= 0 ||
            numeric(projectInputs.width_m) <= 0
        ) {
            toast.error("Length and width must be greater than zero.");
            return;
        }

        setLoading(true);
        setComparison(null);

        const payloadA = makePayload(locationA);
        const payloadB = makePayload(locationB);

        try {
            const [resultA, resultB] = await Promise.all([
                calculateFast(payloadA),
                calculateFast(payloadB),
            ]);

            const totalA = Number(
                resultA?.totals?.total_project_cost
            );

            const totalB = Number(
                resultB?.totals?.total_project_cost
            );

            if (
                !Number.isFinite(totalA) ||
                !Number.isFinite(totalB)
            ) {
                throw new Error(
                    "The calculation response is missing totals or total_project_cost."
                );
            }

            // Retrieve location-specific insights separately.
            const [insightsA, insightsB] = await Promise.all([
                getInsights(payloadA, resultA).catch((error) => {
                    console.warn(
                        "Location A insights unavailable:",
                        error
                    );
                    return resultA?.insights || {};
                }),

                getInsights(payloadB, resultB).catch((error) => {
                    console.warn(
                        "Location B insights unavailable:",
                        error
                    );
                    return resultB?.insights || {};
                }),
            ]);

            const completeA = {
                ...resultA,
                insights: insightsA || resultA?.insights || {},
            };

            const completeB = {
                ...resultB,
                insights: insightsB || resultB?.insights || {},
            };

            setComparison({
                resultA: completeA,
                resultB: completeB,

                inputsA: payloadA,
                inputsB: payloadB,

                totalA,
                totalB,

                difference: totalB - totalA,

                percentage:
                    totalA !== 0
                        ? ((totalB - totalA) / totalA) * 100
                        : null,
            });
        } catch (error) {
            console.error("Comparison failed:", error);
            toast.error(getErrorMessage(error));
        } finally {
            setLoading(false);
        }
    }

    const breakdownRows = comparison
        ? comparisonRows(
            comparison.resultA.breakdown || [],
            comparison.resultB.breakdown || [],
            ["name"]
        ).map((row) => ({
            key: row.key,
            cells: [
                row.a.name || row.b.name || "—",
                fmtMoney(row.amountA, "USD"),
                fmtMoney(row.amountB, "USD"),
                <DifferenceCell
                    a={row.amountA}
                    b={row.amountB}
                />,
                `${numeric(row.a.pct).toFixed(2)}%`,
                `${numeric(row.b.pct).toFixed(2)}%`,
            ],
        }))
        : [];

    const boqRows = comparison
        ? comparisonRows(
            comparison.resultA.boq || [],
            comparison.resultB.boq || [],
            ["activity", "category", "unit"]
        ).map((row) => ({
            key: row.key,
            cells: [
                row.a.activity || row.b.activity || "—",
                row.a.category || row.b.category || "—",
                row.a.unit || row.b.unit || "—",
                fmtNumber(row.quantityA),
                fmtNumber(row.quantityB),
                fmtMoney(row.rateA, "USD"),
                fmtMoney(row.rateB, "USD"),
                fmtMoney(row.amountA, "USD"),
                fmtMoney(row.amountB, "USD"),
                <DifferenceCell
                    a={row.amountA}
                    b={row.amountB}
                />,
            ],
        }))
        : [];

    const utilityRows = comparison
        ? comparisonRows(
            comparison.resultA.utilities || [],
            comparison.resultB.utilities || [],
            ["name", "discipline"]
        ).map((row) => ({
            key: row.key,
            cells: [
                row.a.name || row.b.name || "—",
                row.a.discipline || row.b.discipline || "—",
                fmtMoney(row.amountA, "USD"),
                fmtMoney(row.amountB, "USD"),
                <DifferenceCell
                    a={row.amountA}
                    b={row.amountB}
                />,
            ],
        }))
        : [];

    const demandRows = comparison
        ? [
            ...new Set([
                ...Object.keys(
                    comparison.resultA.utility_demand || {}
                ),
                ...Object.keys(
                    comparison.resultB.utility_demand || {}
                ),
            ]),
        ].map((key) => ({
            key,
            cells: [
                formatInputLabel(key),
                displayValue(
                    comparison.resultA.utility_demand?.[key]
                ),
                displayValue(
                    comparison.resultB.utility_demand?.[key]
                ),
            ],
        }))
        : [];

    const factorRows = comparison
        ? [
            ...new Set([
                ...Object.keys(
                    comparison.resultA.multipliers || {}
                ),
                ...Object.keys(
                    comparison.resultB.multipliers || {}
                ),
                ...Object.keys(
                    comparison.resultA.city_factors || {}
                ),
                ...Object.keys(
                    comparison.resultB.city_factors || {}
                ),
            ]),
        ].map((key) => {
            const groupA =
                comparison.resultA.multipliers?.[key] ??
                comparison.resultA.city_factors?.[key];
            comparison.resultA.market_factors?.city_relative?.[key];

            const groupB =
                comparison.resultB.multipliers?.[key] ??
                comparison.resultB.city_factors?.[key];
            comparison.resultB.market_factors?.city_relative?.[key];

            return {
                key,
                cells: [
                    formatInputLabel(key),
                    displayValue(groupA),
                    displayValue(groupB),
                ],
            };
        })
        : [];
    function exportExcel() {
        if (!comparison) return;

        const workbook = XLSX.utils.book_new();

        const addSheet = (name, rows) => {
            const sheet = XLSX.utils.aoa_to_sheet(rows);

            sheet["!cols"] =
                rows[0]?.map((_, index) => ({
                    wch: Math.min(
                        48,
                        Math.max(
                            14,
                            ...rows
                                .slice(0, 80)
                                .map(
                                    (row) =>
                                        String(row[index] ?? "").length + 2
                                )
                        )
                    ),
                })) || [];

            XLSX.utils.book_append_sheet(workbook, sheet, name);
        };

        addSheet("Executive Summary", [
            ["Project", projectInputs.project_name || "Project Estimate"],
            ["Location A", `${locationA.city}, ${locationA.country}`],
            ["Location B", `${locationB.city}, ${locationB.country}`],
            ["Total Project Cost A (USD)", comparison.totalA],
            ["Total Project Cost B (USD)", comparison.totalB],
            ["Difference B - A (USD)", comparison.difference],
            [
                "Difference vs A (%)",
                comparison.percentage == null
                    ? "N/A"
                    : comparison.percentage,
            ],
        ]);

        addSheet("Cost Breakdown", [
            [
                "Category",
                "Location A (USD)",
                "Location B (USD)",
                "Difference (B-A)",
                "A % of total",
                "B % of total",
            ],
            ...(comparison.resultA.breakdown || []).map((a) => {
                const b =
                    (comparison.resultB.breakdown || []).find(
                        (item) => item.name === a.name
                    ) || {};

                return [
                    a.name,
                    numeric(a.value),
                    numeric(b.value),
                    numeric(b.value) - numeric(a.value),
                    numeric(a.pct),
                    numeric(b.pct),
                ];
            }),
        ]);

        addSheet("BOQ Comparison", [
            [
                "Activity",
                "Category",
                "Unit",
                "A Quantity",
                "B Quantity",
                "A Rate USD",
                "B Rate USD",
                "A Amount USD",
                "B Amount USD",
                "Difference USD",
            ],
            ...comparisonRows(
                comparison.resultA.boq || [],
                comparison.resultB.boq || [],
                ["activity", "category", "unit"]
            ).map((row) => [
                row.a.activity || row.b.activity,
                row.a.category || row.b.category,
                row.a.unit || row.b.unit,
                row.quantityA,
                row.quantityB,
                row.rateA,
                row.rateB,
                row.amountA,
                row.amountB,
                row.amountB - row.amountA,
            ]),
        ]);

        addSheet("Utilities", [
            [
                "System",
                "Discipline",
                "A Amount USD",
                "B Amount USD",
                "Difference USD",
            ],
            ...comparisonRows(
                comparison.resultA.utilities || [],
                comparison.resultB.utilities || [],
                ["name", "discipline"]
            ).map((row) => [
                row.a.name || row.b.name,
                row.a.discipline || row.b.discipline,
                row.amountA,
                row.amountB,
                row.amountB - row.amountA,
            ]),
        ]);

        addSheet("Utility Demand", [
            ["Metric", "Location A", "Location B"],
            ...[
                ...new Set([
                    ...Object.keys(
                        comparison.resultA.utility_demand || {}
                    ),
                    ...Object.keys(
                        comparison.resultB.utility_demand || {}
                    ),
                ]),
            ].map((key) => [
                key,
                displayValue(
                    comparison.resultA.utility_demand?.[key]
                ),
                displayValue(
                    comparison.resultB.utility_demand?.[key]
                ),
            ]),
        ]);

        addSheet("Project Inputs", [
            [
                "Input",
                "Original Project Value",
                "Location A Value",
                "Location B Value",
            ],
            ...Object.keys(projectInputs)
                .sort()
                .map((key) => [
                    key,
                    displayValue(projectInputs[key]),
                    displayValue(comparison.inputsA[key]),
                    displayValue(comparison.inputsB[key]),
                ]),
        ]);

        addSheet("Location Factors", [
            ["Factor", "Location A", "Location B"],
            ...[
                ...new Set([
                    ...Object.keys(
                        comparison.resultA.multipliers || {}
                    ),
                    ...Object.keys(
                        comparison.resultB.multipliers || {}
                    ),
                    ...Object.keys(
                        comparison.resultA.city_factors || {}
                    ),
                    ...Object.keys(
                        comparison.resultB.city_factors || {}
                    ),
                ]),
            ].map((key) => [
                key,
                displayValue(
                    comparison.resultA.multipliers?.[key] ??
                    comparison.resultA.city_factors?.[key]
                ),
                displayValue(
                    comparison.resultB.multipliers?.[key] ??
                    comparison.resultB.city_factors?.[key]
                ),
            ]),
        ]);

        addSheet("Insights", [
            ["Type", "Location A", "Location B"],
            ...["assumptions", "risks", "optimizations"].flatMap(
                (type) => {
                    const a =
                        comparison.resultA.insights?.[type] || [];
                    const b =
                        comparison.resultB.insights?.[type] || [];

                    return Array.from(
                        { length: Math.max(a.length, b.length) },
                        (_, index) => [
                            `${type} ${index + 1}`,
                            displayValue(a[index]),
                            displayValue(b[index]),
                        ]
                    );
                }
            ),
        ]);

        const filename = `${(projectInputs.project_name || "Project").replace(
            /[^a-z0-9]/gi,
            "_"
        )
            }_Location_Comparison.xlsx`;

        XLSX.writeFile(workbook, filename);
    }

    async function exportPdf() {
        if (!reportRef.current || !comparison) return;

        setExportingPdf(true);

        try {
            const filename = `${(projectInputs.project_name || "Project").replace(
                /[^a-z0-9]/gi,
                "_"
            )
                }_Location_Comparison.pdf`;

            await html2pdf()
                .set({
                    margin: 8,
                    filename,
                    image: {
                        type: "jpeg",
                        quality: 0.98,
                    },
                    html2canvas: {
                        scale: 2,
                        useCORS: true,
                        backgroundColor: "#ffffff",
                    },
                    jsPDF: {
                        unit: "mm",
                        format: "a4",
                        orientation: "landscape",
                    },
                    pagebreak: {
                        mode: ["css", "legacy"],
                    },
                })
                .from(reportRef.current)
                .save();
        } catch (error) {
            console.error("Comparison PDF export failed:", error);
            toast.error("Could not create the PDF report.");
        } finally {
            setExportingPdf(false);
        }
    }
    async function handleReportsNavigation() {
        // 1. If comparison was completed, use Location A.
        const existingResult =
            comparison?.resultA ||
            routeLocation.state?.result ||
            null;

        const reportInputs =
            comparison?.inputsA ||
            routeLocation.state?.inputs ||
            projectInputs;

        // 2. An existing estimate is available.
        if (existingResult) {
            navigate("/reports", {
                state: {
                    result: existingResult,
                    inputs: reportInputs,
                    currency: "USD",
                },
            });
            return;
        }

        // 3. No estimate result exists. Calculate the original city.
        if (!projectInputs || Object.keys(projectInputs).length === 0) {
            toast.error("Project inputs are not available. Please open your estimate first.");
            return;
        }

        try {
            const baseResult = await calculateFast(projectInputs);

            // Retrieve insights without blocking the report if AI insights fail.
            const insights = await getInsights(
                projectInputs,
                baseResult
            ).catch((error) => {
                console.warn("Report insights unavailable:", error);
                return baseResult?.insights || {};
            });

            navigate("/reports", {
                state: {
                    result: {
                        ...baseResult,
                        insights: insights || {},
                    },
                    inputs: projectInputs,
                    currency: "USD",
                },
            });

        } catch (error) {
            console.error("Could not prepare city estimate report:", error);
            toast.error(getErrorMessage(error));
        }
    }

    const activeProject = {
        name: projectInputs.project_name || "—",
        location: `${projectInputs.location_city || "—"
            }${projectInputs.location_country
                ? `, ${projectInputs.location_country}`
                : ""
            }`,
        builtUp: `${fmtNumber(builtUpArea)} m²`,
        lastSaved: "—",
    };

    return (
        <div className="flex h-screen w-full overflow-hidden bg-slate-50">
            <Sidebar
                result={routeLocation.state?.result || null}
                inputs={projectInputs}
                liveRateIndex={
                    routeLocation.state?.result?.live_rate_index
                }
                reportsResult={
                    comparison?.resultA ||
                    routeLocation.state?.result ||
                    null
                }
                reportsInputs={
                    comparison?.inputsA ||
                    projectInputs
                }
                onReports={handleReportsNavigation}
                onDashboard={() => navigate("/dashboard")}
                onNewEstimate={() => navigate("/")}
                activeProject={activeProject}
            />

            <div className="flex min-w-0 flex-1 flex-col overflow-y-auto">
                <main className="w-full flex-1 p-4 sm:p-6 lg:p-8">
                    <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                                Compare Options
                            </h1>
                            <p className="mt-1 text-sm text-slate-500 sm:text-base">
                                Compare the complete project estimate across two locations.
                            </p>
                        </div>

                        <button
                            type="button"
                            onClick={() => navigate(-1)}
                            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
                        >
                            <ArrowLeft size={16} />
                            Back
                        </button>
                    </header>

                    <div className="grid grid-cols-1 items-stretch gap-5 xl:grid-cols-2">
                        <LocationCard
                            title="Location A"
                            location={locationA}
                            onChange={(next) => {
                                setLocationA(next);
                                setComparison(null);
                            }}
                            onFindLocation={() => findCityLocation("A")}
                            regions={regions}
                            loading={referenceLoading}
                            findingLocation={findingLocationA}
                        />

                        <LocationCard
                            title="Location B"
                            location={locationB}
                            onChange={(next) => {
                                setLocationB(next);
                                setComparison(null);
                            }}
                            onFindLocation={() => findCityLocation("B")}
                            regions={regions}
                            loading={referenceLoading}
                            findingLocation={findingLocationB}
                        />
                    </div>

                    <section className={`${cardClass} mt-5`}>
                        <h2 className="text-lg font-semibold text-slate-900">
                            Original Project Inputs
                        </h2>

                        <p className="mt-1 text-sm text-slate-500">
                            All inputs from your New Estimate are carried into both calculations. Only the location fields change.
                        </p>

                        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                            {[
                                ["Project", projectInputs.project_name],
                                ["Project type", projectInputs.project_type],
                                ["Industry", projectInputs.industry_type],
                                ["Product", projectInputs.product_category],
                                ["Building type", projectInputs.building_type],
                                [
                                    "Built-up area",
                                    `${fmtNumber(builtUpArea)} m²`,
                                ],
                                [
                                    "Soil",
                                    projectInputs.soil_type ||
                                    projectInputs.soil_condition,
                                ],
                                [
                                    "Foundation",
                                    projectInputs.foundation_type,
                                ],
                                ["Floors", projectInputs.num_floors],
                                [
                                    "Utilities selected",
                                    Array.isArray(projectInputs.utility_scope)
                                        ? projectInputs.utility_scope.join(", ")
                                        : projectInputs.utility_scope,
                                ],
                            ]
                                .filter(
                                    ([, value]) =>
                                        value != null && value !== ""
                                )
                                .map(([label, value]) => (
                                    <div
                                        key={label}
                                        className="rounded-lg bg-slate-50 p-3"
                                    >
                                        <div className="text-xs font-medium uppercase text-slate-500">
                                            {label}
                                        </div>
                                        <div className="mt-1 text-sm font-semibold text-slate-800">
                                            {displayValue(value)}
                                        </div>
                                    </div>
                                ))}
                        </div>

                        <p className="mt-3 text-xs text-slate-400">
                            The complete input set—not only the fields shown above—is included in both calculation requests and in the Excel report.
                        </p>
                    </section>

                    <div className="mt-6 flex justify-center">
                        <button
                            type="button"
                            onClick={compareCosts}
                            disabled={loading || referenceLoading}
                            className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-slate-900 px-7 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto sm:min-w-72"
                        >
                            {loading ? (
                                <>
                                    <Loader2
                                        size={18}
                                        className="animate-spin"
                                    />
                                    Calculating both full estimates...
                                </>
                            ) : (
                                <>
                                    <GitCompareArrows size={18} />
                                    Compare Full Project Estimates
                                </>
                            )}
                        </button>
                    </div>

                    {comparison && (
                        <>
                            <div className="mt-8 flex flex-wrap items-center justify-between gap-3">
                                <div>
                                    <h2 className="text-xl font-bold text-slate-900">
                                        Full Comparison Results
                                    </h2>
                                    <p className="mt-1 text-sm text-slate-500">
                                        Detailed comparison of the calculation outputs for both locations.
                                    </p>
                                </div>

                                <div className="flex flex-wrap gap-2">
                                    <button
                                        type="button"
                                        onClick={exportExcel}
                                        className="inline-flex items-center gap-2 rounded-lg border border-emerald-300 bg-white px-4 py-2.5 text-sm font-semibold text-emerald-700 hover:bg-emerald-50"
                                    >
                                        <FileSpreadsheet size={17} />
                                        Download Excel
                                    </button>

                                    <button
                                        type="button"
                                        onClick={exportPdf}
                                        disabled={exportingPdf}
                                        className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
                                    >
                                        {exportingPdf ? (
                                            <Loader2
                                                size={17}
                                                className="animate-spin"
                                            />
                                        ) : (
                                            <FileDown size={17} />
                                        )}
                                        {exportingPdf
                                            ? "Preparing PDF..."
                                            : "Download PDF"}
                                    </button>
                                </div>
                            </div>

                            <div
                                ref={reportRef}
                                className="mt-5 space-y-5 bg-white p-4 sm:p-6"
                            >
                                <section className={cardClass}>
                                    <SectionHeading
                                        title={`${projectInputs.project_name ||
                                            "Project"
                                            } — Executive Summary`}
                                        description={`${locationA.city
                                            }, ${locationA.country
                                            } compared with ${locationB.city
                                            }, ${locationB.country}`}
                                    />

                                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                                        {[
                                            [
                                                "Location A total",
                                                comparison.totalA,
                                            ],
                                            [
                                                "Location B total",
                                                comparison.totalB,
                                            ],
                                            [
                                                "Difference (B − A)",
                                                comparison.difference,
                                            ],
                                        ].map(([label, value]) => (
                                            <div
                                                key={label}
                                                className="rounded-lg bg-slate-50 p-4"
                                            >
                                                <div className="text-sm text-slate-500">
                                                    {label}
                                                </div>
                                                <div className="mt-1 break-words text-xl font-bold text-slate-900">
                                                    {fmtMoney(value, "USD")}
                                                </div>
                                            </div>
                                        ))}
                                    </div>

                                    <p className="mt-4 text-sm text-slate-600">
                                        {comparison.percentage == null
                                            ? "Percentage difference unavailable because Location A total is zero."
                                            : `Location B is ${Math.abs(
                                                comparison.percentage
                                            ).toFixed(2)}% ${comparison.percentage > 0
                                                ? "more expensive"
                                                : comparison.percentage < 0
                                                    ? "less expensive"
                                                    : "the same cost"
                                            } than Location A.`}
                                    </p>
                                </section>

                                <section className={cardClass}>
                                    <SectionHeading
                                        title="Category-wise Cost Breakdown"
                                        description="Every cost category returned by the estimator, matched by category name."
                                    />

                                    <ComparisonTable
                                        headers={[
                                            "Category",
                                            "Location A",
                                            "Location B",
                                            "Difference (B − A)",
                                            "A %",
                                            "B %",
                                        ]}
                                        rows={breakdownRows}
                                    />
                                </section>

                                <section className={cardClass}>
                                    <SectionHeading
                                        title="Complete Bill of Quantities"
                                        description="BOQ items are matched by activity, category and unit. Quantities and rates are shown separately for each location."
                                    />

                                    <ComparisonTable
                                        headers={[
                                            "Activity",
                                            "Category",
                                            "Unit",
                                            "A Qty",
                                            "B Qty",
                                            "A Rate",
                                            "B Rate",
                                            "A Amount",
                                            "B Amount",
                                            "Difference",
                                        ]}
                                        rows={boqRows}
                                    />
                                </section>

                                <section className={cardClass}>
                                    <SectionHeading
                                        title="Utilities & Process Cost Comparison"
                                    />

                                    <ComparisonTable
                                        headers={[
                                            "System",
                                            "Discipline",
                                            "Location A",
                                            "Location B",
                                            "Difference",
                                        ]}
                                        rows={utilityRows}
                                    />

                                    <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                                        <div className="rounded-lg bg-slate-50 p-3 text-sm">
                                            Location A utility total:{" "}
                                            <strong>
                                                {fmtMoney(
                                                    comparison.resultA.utilities_total || 0,
                                                    "USD"
                                                )}
                                            </strong>
                                        </div>

                                        <div className="rounded-lg bg-slate-50 p-3 text-sm">
                                            Location B utility total:{" "}
                                            <strong>
                                                {fmtMoney(
                                                    comparison.resultB.utilities_total || 0,
                                                    "USD"
                                                )}
                                            </strong>
                                        </div>
                                    </div>
                                </section>

                                <section className={cardClass}>
                                    <SectionHeading
                                        title="Utility Demand Comparison"
                                    />

                                    <ComparisonTable
                                        headers={[
                                            "Demand metric",
                                            "Location A",
                                            "Location B",
                                        ]}
                                        rows={demandRows}
                                    />
                                </section>

                                <section className={cardClass}>
                                    <SectionHeading
                                        title="Location Cost Factors & Multipliers"
                                    />

                                    <ComparisonTable
                                        headers={[
                                            "Factor",
                                            "Location A",
                                            "Location B",
                                        ]}
                                        rows={factorRows}
                                    />
                                </section>

                                <section className={cardClass}>
                                    <SectionHeading
                                        title="Project Inputs Carried Into Both Estimates"
                                        description="The original project configuration is preserved; only the location fields differ."
                                    />

                                    <ComparisonTable
                                        headers={[
                                            "Input",
                                            "Location A request",
                                            "Location B request",
                                        ]}
                                        rows={Object.keys(projectInputs)
                                            .sort()
                                            .map((key) => ({
                                                key,
                                                cells: [
                                                    formatInputLabel(key),
                                                    displayValue(
                                                        comparison.inputsA[key]
                                                    ),
                                                    displayValue(
                                                        comparison.inputsB[key]
                                                    ),
                                                ],
                                            }))}
                                    />
                                </section>

                                <section className={cardClass}>
                                    <SectionHeading
                                        title="Location-specific Assumptions, Risks & Optimizations"
                                    />

                                    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                                        <div className="space-y-3">
                                            <h4 className="font-semibold text-slate-800">
                                                Location A — {locationA.city}
                                            </h4>

                                            <InsightList
                                                title="Assumptions"
                                                items={
                                                    comparison.resultA.insights?.assumptions
                                                }
                                            />

                                            <InsightList
                                                title="Risks"
                                                items={
                                                    comparison.resultA.insights?.risks
                                                }
                                            />

                                            <InsightList
                                                title="Optimizations"
                                                items={
                                                    comparison.resultA.insights?.optimizations
                                                }
                                            />
                                        </div>

                                        <div className="space-y-3">
                                            <h4 className="font-semibold text-slate-800">
                                                Location B — {locationB.city}
                                            </h4>

                                            <InsightList
                                                title="Assumptions"
                                                items={
                                                    comparison.resultB.insights?.assumptions
                                                }
                                            />

                                            <InsightList
                                                title="Risks"
                                                items={
                                                    comparison.resultB.insights?.risks
                                                }
                                            />

                                            <InsightList
                                                title="Optimizations"
                                                items={
                                                    comparison.resultB.insights?.optimizations
                                                }
                                            />
                                        </div>
                                    </div>
                                </section>
                            </div>
                        </>
                    )}

                    <footer className="py-6 text-center text-xs text-slate-400">
                        Both estimates use the same original project inputs.
                        Location-specific factors are recalculated separately.
                    </footer>
                </main>
            </div>
        </div>
    );
}