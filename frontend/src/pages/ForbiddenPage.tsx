import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/Button'

export function ForbiddenPage() {
  return (
    <div className="flex h-screen flex-col items-center justify-center gap-3 bg-gray-50 px-4 text-center">
      <p className="text-sm font-semibold text-amber-600">403</p>
      <h1 className="text-xl font-semibold text-gray-900">No tienes acceso a esta sección</h1>
      <p className="max-w-sm text-sm text-gray-500">
        Tu rol actual no tiene el permiso necesario para ver esta página. Si crees que es un error,
        contacta a un administrador.
      </p>
      <Link to="/">
        <Button variant="secondary">Volver al inicio</Button>
      </Link>
    </div>
  )
}
