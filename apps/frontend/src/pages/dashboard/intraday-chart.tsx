import { useAmountFormatting } from "@wealthfolio/ui";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface IntradayChartPoint {
  at: string;
  gain: number | null;
}

export function IntradayChart({
  points,
  currency,
  timezone,
}: {
  points: IntradayChartPoint[];
  currency: string;
  timezone?: string | null;
}) {
  const { formatAmount } = useAmountFormatting();
  const time = new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
    timeZone: timezone ?? undefined,
  });
  const data = points.map((point) => ({ ...point, instant: Date.parse(point.at) }));
  return (
    <div aria-hidden="true" className="h-56 w-full md:h-70">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 12, right: 20, left: 8, bottom: 8 }}>
          <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="instant"
            type="number"
            domain={["dataMin", "dataMax"]}
            tickFormatter={(value: number) => time.format(value)}
            tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
          />
          <YAxis
            width={90}
            domain={([minimum, maximum]: readonly [number, number]) =>
              minimum === maximum
                ? [minimum - 1, maximum + 1]
                : [Math.min(0, minimum), Math.max(0, maximum)]
            }
            tickFormatter={(value: number) => formatAmount(value, currency, true)}
            tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
          />
          <Tooltip
            labelFormatter={(label) => time.format(Number(label))}
            formatter={(value) => [
              value == null ? "Unavailable" : formatAmount(Number(value), currency, true),
              "Investment gain",
            ]}
          />
          <Area
            dataKey="gain"
            type="linear"
            stroke="var(--investments)"
            fill="var(--investments)"
            fillOpacity={0.1}
            connectNulls={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
