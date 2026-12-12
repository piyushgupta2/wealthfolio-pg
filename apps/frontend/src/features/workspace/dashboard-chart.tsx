import type { Performance, PortfolioChart } from "@/api/dashboard";
import {
  useAmountFormatting,
  useDateFormatting,
  useDirection,
  useIsMobile,
  useNumberFormatting,
} from "@wealthfolio/ui";
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const chartNumber = (value: string | null) =>
  value === null || !Number.isFinite(Number(value)) ? null : Number(value);

const chartTitles: Record<PortfolioChart | "gain", string> = {
  income: "Monthly investment income",
  twr: "Time-weighted return over time",
  netWorth: "Net worth over time",
  gain: "Cumulative investment gain",
};

interface ValueChartProps {
  data: Performance;
  type: PortfolioChart | "gain";
  periodId: string;
}

function incomeRows(months: Performance["monthlyIncome"]) {
  let cumulative: number | null = 0;
  return months.map(({ month, value: raw }) => {
    const value = chartNumber(raw);
    cumulative = cumulative === null || value === null ? null : cumulative + value;
    return { day: month + "-01", value, cumulative };
  });
}

export function ValueChart({ data, type, periodId }: ValueChartProps) {
  const dates = useDateFormatting();
  const amounts = useAmountFormatting();
  const numbers = useNumberFormatting();
  const rtl = useDirection() === "rtl";
  const mobile = useIsMobile();
  const monthly = type === "income" ? incomeRows(data.monthlyIncome) : null;
  const showCumulative = monthly?.[1]?.cumulative != null;
  const rows =
    monthly ??
    data.series
      .filter((row) => row.day >= data.start && row.day <= data.end)
      .map((row) => ({
        day: row.day,
        value: chartNumber(type === "twr" ? row.twr : type === "gain" ? row.gain : row.netWorth),
      }));
  const title = chartTitles[type];
  const formatValue = (value: number, compact = false) =>
    type === "twr"
      ? numbers.formatPercent(value, { digits: compact ? 1 : 2 })
      : compact
        ? amounts.formatCompactAmount(value, data.baseCurrency)
        : amounts.formatAmount(value, data.baseCurrency);
  const formatDate = (day: string, short = false) =>
    dates.formatCalendarDate(day, {
      month: "short",
      ...(type !== "income" && { day: "numeric" }),
      ...(!short && { year: "numeric" }),
    });
  const known = rows.filter((row) => row.value !== null);
  if (known.length < (type === "income" ? 1 : 2)) {
    return (
      <p className="text-muted-foreground py-10 text-center text-sm">
        {type === "income"
          ? "No published monthly income for this period."
          : "At least two available valuations are needed to draw this chart."}
      </p>
    );
  }
  return (
    <figure aria-labelledby="insights-chart-title" aria-describedby={periodId} className="min-w-0">
      <figcaption id="insights-chart-title" className="mb-2 text-sm font-medium">
        {title}
      </figcaption>
      <div className="h-64 w-full min-w-0 sm:h-80 lg:h-96">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 10, left: 10, bottom: 4 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 3" />
            <XAxis
              dataKey="day"
              minTickGap={32}
              tickLine={false}
              axisLine={false}
              reversed={rtl}
              tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
              tickFormatter={(day: string) => formatDate(day, true)}
            />
            <YAxis
              width={56}
              orientation={rtl ? "right" : "left"}
              tickLine={false}
              axisLine={false}
              tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
              tickFormatter={(value: number) => formatValue(value, true)}
            />
            {showCumulative && (
              <YAxis
                yAxisId="cumulative"
                width={56}
                orientation={rtl ? "left" : "right"}
                hide={mobile}
                tickLine={false}
                axisLine={false}
                tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                tickFormatter={(value: number) => formatValue(value, true)}
              />
            )}
            {showCumulative && <Legend wrapperStyle={{ fontSize: 12 }} />}
            <Tooltip
              labelFormatter={(day) => (typeof day === "string" ? formatDate(day) : "")}
              formatter={(value) =>
                typeof value === "number" ? formatValue(value) : "Unavailable"
              }
              contentStyle={{
                background: "var(--popover)",
                borderColor: "var(--border)",
                color: "var(--popover-foreground)",
                borderRadius: 8,
              }}
            />
            {type === "income" ? (
              <Bar
                dataKey="value"
                name="Monthly income"
                fill="var(--chart-2)"
                radius={3}
                maxBarSize={34}
                isAnimationActive={false}
              />
            ) : type === "twr" ? (
              <Line
                dataKey="value"
                name="Time-weighted return"
                stroke="var(--chart-1)"
                strokeWidth={2}
                dot={false}
                connectNulls={false}
                isAnimationActive={false}
              />
            ) : (
              <Area
                dataKey="value"
                name={type === "gain" ? "Investment gain" : "Net worth"}
                stroke="var(--investments)"
                fill="var(--investments)"
                fillOpacity={0.16}
                strokeWidth={2}
                connectNulls={false}
                isAnimationActive={false}
              />
            )}
            {showCumulative && (
              <Line
                yAxisId="cumulative"
                dataKey="cumulative"
                name="Cumulative income"
                stroke="var(--chart-1)"
                strokeWidth={2}
                dot={false}
                connectNulls={false}
                isAnimationActive={false}
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
