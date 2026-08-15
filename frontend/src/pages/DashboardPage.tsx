import { useAuth } from '@/auth/AuthContext'
import { useApiResource } from '@/hooks/useApiResource'
import {
  getCompany,
  listCategories,
  listKitchenStations,
  listLocations,
  listPaymentMethods,
  listProducts,
  listUsers,
} from '@/api/resources'
import { Card, CardBody, CardHeader } from '@/components/ui/Card'
import { Badge } from '@/components/ui/Badge'
import { Spinner } from '@/components/ui/Spinner'
import { Breadcrumbs } from '@/components/layout/Breadcrumbs'

interface ChecklistRowProps {
  label: string
  count: number | null
  loading: boolean
  error: 'forbidden' | 'failed' | null
  hint: string
}

function ChecklistRow({ label, count, loading, error, hint }: ChecklistRowProps) {
  return (
    <li className="flex items-center justify-between gap-4 py-3">
      <div>
        <p className="text-sm font-medium text-gray-900">{label}</p>
        <p className="text-sm text-gray-500">{hint}</p>
      </div>
      <div className="shrink-0">
        {loading && <Spinner className="h-4 w-4" />}
        {!loading && error === 'forbidden' && <Badge tone="neutral">Sin acceso</Badge>}
        {!loading && error === 'failed' && <Badge tone="danger">Error al cargar</Badge>}
        {!loading && error === null && count !== null && (
          <Badge tone={count > 0 ? 'success' : 'warning'}>
            {count > 0 ? `${count} configurado${count === 1 ? '' : 's'}` : 'Pendiente'}
          </Badge>
        )}
      </div>
    </li>
  )
}

export function DashboardPage() {
  const { me, hasPermission } = useAuth()

  const company = useApiResource(getCompany, hasPermission('company.manage'))
  const locations = useApiResource(listLocations, hasPermission('locations.view'))
  const users = useApiResource(listUsers, hasPermission('users.view'))
  const categories = useApiResource(listCategories, hasPermission('categories.view'))
  const products = useApiResource(listProducts, hasPermission('products.view'))
  const kitchenStations = useApiResource(listKitchenStations, hasPermission('kitchen_stations.view'))
  const paymentMethods = useApiResource(listPaymentMethods, hasPermission('payment_methods.view'))

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <Breadcrumbs items={[{ label: 'Dashboard' }]} />

      <div>
        <h1 className="text-xl font-semibold text-gray-900">
          Hola, {me?.user.nombre.split(' ')[0]} 👋
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          Este es el centro de configuración de {me?.company.razon_social}. A medida que completes
          cada sección, tu equipo podrá empezar a operar.
        </p>
      </div>

      <Card>
        <CardHeader
          title="Empresa"
          description={
            hasPermission('company.manage')
              ? undefined
              : 'Tu rol no tiene acceso a los datos de la empresa.'
          }
        />
        <CardBody>
          {hasPermission('company.manage') ? (
            company.loading ? (
              <div className="flex justify-center py-4">
                <Spinner />
              </div>
            ) : company.error || !company.data ? (
              <p className="text-sm text-red-600">No se pudo cargar la información de la empresa.</p>
            ) : (
              <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <dt className="text-xs uppercase tracking-wide text-gray-500">Razón social</dt>
                  <dd className="text-sm font-medium text-gray-900">{company.data.razon_social}</dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wide text-gray-500">RUT</dt>
                  <dd className="text-sm font-medium text-gray-900">{company.data.rut}</dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wide text-gray-500">Estado</dt>
                  <dd>
                    <Badge tone={company.data.activo ? 'success' : 'danger'}>
                      {company.data.activo ? 'Activa' : 'Inactiva'}
                    </Badge>
                  </dd>
                </div>
              </dl>
            )
          ) : (
            <p className="text-sm text-gray-500">
              Empresa: <span className="font-medium text-gray-900">{me?.company.razon_social}</span>
            </p>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="Estado de configuración"
          description="Qué falta definir antes de empezar a operar el local."
        />
        <CardBody>
          <ul className="divide-y divide-gray-100">
            <ChecklistRow
              label="Locales"
              count={locations.data?.length ?? null}
              loading={locations.loading}
              error={locations.error}
              hint="Sucursales o puntos de atención de la empresa."
            />
            <ChecklistRow
              label="Usuarios"
              count={users.data?.length ?? null}
              loading={users.loading}
              error={users.error}
              hint="Personas con acceso al sistema y sus roles."
            />
            <ChecklistRow
              label="Categorías"
              count={categories.data?.length ?? null}
              loading={categories.loading}
              error={categories.error}
              hint="Organización del catálogo de productos."
            />
            <ChecklistRow
              label="Productos"
              count={products.data?.length ?? null}
              loading={products.loading}
              error={products.error}
              hint="Catálogo de venta del local."
            />
            <ChecklistRow
              label="Estaciones de cocina"
              count={kitchenStations.data?.length ?? null}
              loading={kitchenStations.loading}
              error={kitchenStations.error}
              hint="Puntos de preparación (cocina, barra, despacho…)."
            />
            <ChecklistRow
              label="Medios de pago"
              count={paymentMethods.data?.length ?? null}
              loading={paymentMethods.loading}
              error={paymentMethods.error}
              hint="Formas de cobro habilitadas para el local."
            />
          </ul>
        </CardBody>
      </Card>
    </div>
  )
}
