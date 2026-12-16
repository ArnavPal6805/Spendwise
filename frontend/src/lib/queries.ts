/** TanStack Query hooks: one place for server state, cache keys and invalidation. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import type {
  Account, Category, Goal, ImportBatch, Notification, Overview, Rule, Subscription, TransactionPage, Trends,
} from './types'

export const keys = {
  overview: (month: string) => ['overview', month] as const,
  trends: (month: string, months: number) => ['trends', month, months] as const,
  transactions: (params: Record<string, unknown>) => ['transactions', params] as const,
  categories: ['categories'] as const,
  categoryUsage: ['categories', 'usage'] as const,
  rules: ['rules'] as const,
  accounts: ['accounts'] as const,
  goals: ['goals'] as const,
  subscriptions: ['subscriptions'] as const,
  notifications: ['notifications'] as const,
  imports: ['imports'] as const,
  aiStatus: ['ai-status'] as const,
}

/** After any write, refresh everything derived from transactions. */
export function useInvalidateFinance() {
  const qc = useQueryClient()
  return () => Promise.all(
    ['overview', 'trends', 'transactions', 'budgets', 'subscriptions', 'notifications', 'imports', 'categories', 'rules', 'accounts']
      .map(key => qc.invalidateQueries({ queryKey: [key] })),
  )
}

export const useOverview = (month: string) =>
  useQuery({ queryKey: keys.overview(month), queryFn: () => api.get<Overview>('/analytics/overview', { month }) })

export const useTrends = (month: string, months = 6) =>
  useQuery({ queryKey: keys.trends(month, months), queryFn: () => api.get<Trends>('/analytics/trends', { month, months }) })

export const useTransactions = (params: Record<string, string | number | boolean | undefined>) =>
  useQuery({
    queryKey: keys.transactions(params),
    queryFn: () => api.get<TransactionPage>('/transactions', params),
    placeholderData: keepPreviousData,
  })

export const useCategories = () =>
  useQuery({ queryKey: keys.categories, queryFn: () => api.get<Category[]>('/categories'), staleTime: 60_000 })

export const useCategoryUsage = () =>
  useQuery({
    queryKey: keys.categoryUsage,
    queryFn: () => api.get<{ transactions: Record<string, number>; rules: Record<string, number> }>('/categories/usage'),
  })

export const useRules = () => useQuery({ queryKey: keys.rules, queryFn: () => api.get<Rule[]>('/rules') })
export const useAccounts = () => useQuery({ queryKey: keys.accounts, queryFn: () => api.get<Account[]>('/accounts') })
export const useGoals = () => useQuery({ queryKey: keys.goals, queryFn: () => api.get<Goal[]>('/goals') })
export const useSubscriptions = () =>
  useQuery({ queryKey: keys.subscriptions, queryFn: () => api.get<Subscription[]>('/subscriptions') })
export const useNotifications = () =>
  useQuery({ queryKey: keys.notifications, queryFn: () => api.get<Notification[]>('/notifications'), refetchInterval: 5 * 60_000 })
export const useImports = () => useQuery({ queryKey: keys.imports, queryFn: () => api.get<ImportBatch[]>('/imports') })
export const useAIStatus = () =>
  useQuery({ queryKey: keys.aiStatus, queryFn: () => api.get<{ enabled: boolean; model: string | null }>('/ai/status'), staleTime: Infinity })

/** Generic mutation that refreshes finance data afterwards. */
export function useFinanceMutation<TVars, TResult = unknown>(fn: (vars: TVars) => Promise<TResult>) {
  const invalidate = useInvalidateFinance()
  return useMutation({ mutationFn: fn, onSuccess: () => invalidate() })
}

export function useGoalMutation<TVars, TResult = unknown>(fn: (vars: TVars) => Promise<TResult>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => Promise.all([qc.invalidateQueries({ queryKey: keys.goals }), qc.invalidateQueries({ queryKey: keys.notifications })]),
  })
}
