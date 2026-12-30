import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { formatINR, formatMonthLabel } from '../lib/format'
import { useTheme } from '../contexts/ThemeContext'

export interface CategorySlice {
  category_slug: string
  category_name: string
  color: string
  amount: number
  percentage: number
}

export function CategoryDonut({ data }: { data: CategorySlice[] }) {
  const { theme } = useTheme()
  if (!data.length) {
    return (
      <div className="h-64 flex items-center justify-center text-sm text-[var(--ink-muted)]">
        No spending data yet.
      </div>
    )
  }
  const top = data.slice(0, 7)
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-center">
      <div className="h-60">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={top} dataKey="amount" nameKey="category_name" innerRadius={58} outerRadius={88} paddingAngle={2} stroke="none">
              {top.map((entry) => (
                <Cell key={entry.category_slug} fill={entry.color} />
              ))}
            </Pie>
            <Tooltip
              formatter={(val: number) => formatINR(val)}
              contentStyle={{
                backgroundColor: theme === 'dark' ? '#2d2b28' : '#f4f2e8',
                borderColor: theme === 'dark' ? 'rgba(229,225,206,0.25)' : 'rgba(45,43,40,0.25)',
                color: theme === 'dark' ? '#e5e1ce' : '#2d2b28',
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="space-y-2">
        {top.map((item) => (
          <div key={item.category_slug} className="flex items-center justify-between text-sm">
            <div className="flex items-center gap-2 min-w-0">
              <span className="h-2.5 w-2.5 rounded-full shrink-0" style={{ backgroundColor: item.color }} />
              <span className="truncate text-[var(--ink)]">{item.category_name}</span>
            </div>
            <div className="tabular-nums font-semibold text-[var(--ink)] ml-2 whitespace-nowrap">
              {formatINR(item.amount)}{' '}
              <span className="text-xs font-normal text-[var(--ink-muted)]">({item.percentage}%)</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export interface MonthlyTrendPoint {
  month: string
  spent: number
  income: number
  isForecast?: boolean
}

export function MonthlyForecastBarChart({ data }: { data: MonthlyTrendPoint[] }) {
  const { theme } = useTheme()
  if (!data.length) {
    return (
      <div className="h-64 flex items-center justify-center text-sm text-[var(--ink-muted)]">
        Upload statements to see monthly trends.
      </div>
    )
  }
  const tickColor = theme === 'dark' ? '#b5ae9a' : '#625d52'
  const gridColor = theme === 'dark' ? 'rgba(229,225,206,0.14)' : 'rgba(45,43,40,0.14)'
  const primaryBar = theme === 'dark' ? '#f06418' : '#c24800'
  const forecastBar = theme === 'dark' ? '#e5e1ce' : '#2d2b28'

  const formatted = data.map((d) => ({
    ...d,
    label: d.isForecast ? `${formatMonthLabel(d.month)} (Est.)` : formatMonthLabel(d.month),
  }))

  return (
    <div className="h-64">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={formatted} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={gridColor} vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 12, fill: tickColor }} axisLine={false} tickLine={false} />
          <YAxis
            tick={{ fontSize: 11, fill: tickColor }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v) => `₹${Math.round(v / 1000)}k`}
          />
          <Tooltip
            formatter={(val: number) => formatINR(val)}
            contentStyle={{
              backgroundColor: theme === 'dark' ? '#2d2b28' : '#f4f2e8',
              borderColor: theme === 'dark' ? 'rgba(229,225,206,0.25)' : 'rgba(45,43,40,0.25)',
              color: theme === 'dark' ? '#e5e1ce' : '#2d2b28',
            }}
          />
          <Bar dataKey="spent" name="Spending" radius={[2, 2, 0, 0]}>
            {formatted.map((entry, idx) => (
              <Cell key={idx} fill={entry.isForecast ? forecastBar : primaryBar} fillOpacity={entry.isForecast ? 0.65 : 0.95} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
