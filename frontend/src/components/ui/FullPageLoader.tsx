import { Spinner } from './Spinner'

export function FullPageLoader({ label = 'Cargando…' }: { label?: string }) {
  return (
    <div className="flex h-screen w-full flex-col items-center justify-center gap-3 bg-gray-50">
      <Spinner className="h-8 w-8" />
      <p className="text-sm text-gray-500">{label}</p>
    </div>
  )
}
