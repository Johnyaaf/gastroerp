# GastroERP — Especificación Funcional (Product Requirements)

**Versión:** 0.1 — Fase 0 (Investigación y especificación)
**Estado:** Pendiente de validación por el Product Owner antes de iniciar Fase 1
**Alcance de esta fase:** NO incluye código. Solo especificación.

---

## 0. Resumen ejecutivo

GastroERP es un sistema ERP/POS gastronómico diseñado para operar primero en un
restaurante real, con una arquitectura que desde el día uno soporta el salto a
producto SaaS multi-restaurante.

El diferenciador central frente a Fudo y soluciones similares no es la lista de
funcionalidades — es prácticamente la misma industria y las mismas necesidades —
sino **la integridad del dato entre módulos**: que cada venta, cada compra y cada
ajuste de stock queden conectados de forma trazable, auditable y consistente,
sin atajos que rompan esa cadena cuando el negocio crece o cuando el usuario
comete un error operativo.

---

## 1. Hallazgos de la investigación (benchmark funcional)

Esto es investigación de mercado y experiencia de usuarios reales, no ingeniería
inversa de código ni copia de diseño. Se usa para decidir qué construir distinto.

### 1.1 Qué hace bien la categoría (Fudo y comparables)
- Operación 100% en la nube, sin instalación local, multi-dispositivo sin costo
  adicional por equipo.
- Comandas digitales del salón a cocina sin papel.
- Gestión de mesas, mostrador y delivery unificada en una sola pantalla.
- Roles de usuario configurables y permisos por acción.
- Integración con medios de pago y apps de delivery externas (Rappi, PedidosYa, etc.)
- Módulo fiscal como complemento pagado aparte (no viene "gratis" en el plan base).

### 1.2 Debilidades reales reportadas por usuarios — oportunidades de diseño
Estas son quejas documentadas de usuarios reales de Fudo, no suposiciones:

1. **Sin modo offline.** Si cae internet, el POS no vende. Para un restaurante real
   esto es un riesgo operacional crítico (hora punta sin conexión = caja parada).
   → **Decisión de diseño a validar en Fase de arquitectura:** el frontend del POS
   debe poder seguir tomando pedidos localmente y sincronizar cuando vuelve la
   conexión, o al menos degradar con gracia (cola local + reintento).

2. **El descuento de inventario está atado a la carga de facturas de compra, no a
   una receta real vinculada al producto vendido.** Un usuario lo describe así:
   el sistema vende "de acuerdo a disponibilidad" cargada por compras, pero si el
   producto no fue ingresado como compra (aunque exista físicamente), el sistema
   no lo reconoce como stock, y si se vende sin receta bien configurada, el
   consumo de insumos no refleja la realidad.
   → Esta es precisamente la regla de negocio crítica que ya identificaste en el
   brief (sección 18 del prompt original). La solución: el consumo de inventario
   SIEMPRE se dispara desde la **receta del producto vendido**, en el evento de
   negocio correcto (ver sección 6 de este documento), nunca desde la carga de
   una factura de compra. La compra alimenta el stock; la venta con receta lo
   descuenta. Son dos flujos separados y ambos deben ser consistentes.

3. **Costo de la propuesta completa más alto de lo que aparenta el plan base**
   (módulos de facturación, delivery y KDS se cobran aparte). No es un problema
   técnico, pero confirma que el mercado valora un producto propio con costos
   predecibles — relevante para cuando definamos el modelo de precios SaaS, no
   para el MVP.

4. **Migración de UI entre versiones (v2 a v3) deja partes del sistema con
   experiencias inconsistentes durante la transición.** Lección de arquitectura:
   diseñar el frontend con un sistema de diseño único desde el inicio para evitar
   este tipo de fragmentación futura.

### 1.3 Estándar de industria confirmado por investigación (KDS)
- Los KDS modernos ya no usan solo dos estados ("pedido" / "listo"). Usan estados
  intermedios (ej. en preparación, en pausa) porque la ausencia de estados
  intermedios genera confusión en cocina ("¿está cocinándose o no lo ha tomado
  nadie?"). GastroERP debe modelar el ciclo de vida del ítem de comanda con al
  menos: `NUEVO → RECIBIDO → EN_PREPARACION → LISTO → ENTREGADO`, más un estado
  `CANCELADO`.
- El ruteo por estación (cocina, barra, despacho) es estándar, no un lujo:
  cada ítem de la comanda debe poder enrutarse a la estación de preparación que
  corresponda según su categoría/receta.
- El agrupamiento de pedidos de una misma mesa que llegan en oleadas distintas
  (para que cocina no dispare ítems sueltos y descoordinados) es una práctica de
  sistemas modernos a considerar como mejora futura, no crítica para el MVP.

### 1.4 Estándar de industria confirmado (costeo gastronómico)
- El indicador clave no es solo "costo receta" sino la **varianza entre costo
  teórico (según receta estándar) y costo real (según consumo físico de
  inventario)**. Esta varianza es la que revela merma, robo, error de porcionado
  o receta mal configurada — y es exactamente lo que Fudo hace mal según los
  usuarios (punto 1.2.2). Este es un candidato fuerte a ser el **reporte
  diferenciador** de GastroERP.
- Los métodos de valorización estándar en la industria son costo promedio
  ponderado (CPP) y FIFO. CPP es más simple de operar y es el que ya pediste
  como base; FIFO es preferido cuando hay alta rotación de perecederos y se
  quiere minimizar desperdicio por vencimiento. Se deja documentado como
  ampliación futura, tal como definiste.
- El "costo primario" (food cost + labor cost) como % de ingresos es el KPI
  gerencial más usado en la industria para evaluar salud financiera. GastroERP
  debe poder calcular al menos el food cost % aunque el labor cost quede fuera
  del alcance del MVP (no hay módulo de RRHH todavía).

### 1.5 Contexto fiscal Chile (SII) — hallazgo relevante para arquitectura
Certificarse directamente ante el SII para emitir DTE (boleta/factura
electrónica) implica un proceso técnico de varias etapas y semanas de trabajo,
más mantención constante porque el SII cambia esquemas cada año. El estándar de
mercado — incluso entre otros ERPs — es integrar la emisión de DTE a través de
un proveedor especializado vía API REST (varios existen: OpenFactura, Bsale,
SimpleAPI, Wasabil, etc.), que gestiona el certificado digital, la firma y los
folios (CAF), dejando a GastroERP solo la responsabilidad de construir el
documento y enviarlo.

→ **Decisión propuesta (a validar):** GastroERP NO debe intentar la
certificación directa ante el SII en el MVP. El módulo Fiscal se construye como
un adaptador desacoplado (patrón puerto/adaptador) que llama a un proveedor DTE
externo. Esto es coherente con tu regla de la sección 6 ("Este módulo debe estar
desacoplado del núcleo del POS") y reduce drásticamente el riesgo y tiempo de
la Fase 12. El proveedor específico se evalúa más adelante (no es una decisión
de esta fase).

---

## 2. Alcance

### 2.1 Dentro del alcance del MVP (restaurante real, un solo local)
- Gestión de mesas, mostrador y comandas para un local.
- KDS con estados intermedios y ruteo por estación.
- Caja con turnos, arqueo y medios de pago múltiples.
- Inventario con movimientos trazables y costeo por promedio ponderado.
- Recetas con cálculo de costo y margen.
- Compras y proveedores básico (orden de compra → recepción → actualización de
  costo y stock).
- Reportes operativos y de rentabilidad esenciales (sección 7).
- Roles, permisos y auditoría.
- Arquitectura preparada para múltiples locales y múltiples tenants, aunque el
  MVP se opere con **una sola empresa y un solo local**.

### 2.2 Fuera del alcance del MVP → `FUTURE_FEATURES.md`
- Múltiples locales operando simultáneamente (la arquitectura lo soporta, la
  operación real del primer restaurante no lo necesita todavía).
- Portal SaaS de autoservicio (alta de nuevos tenants sin intervención manual).
- Tienda online / pedidos vía WhatsApp con agente IA.
- Integración con apps de delivery externas (Rappi, PedidosYa, Uber Eats).
- Reservas.
- CRM / fidelización de clientes.
- Módulo de RRHH y costo de mano de obra.
- FIFO como método de costeo alternativo (arquitectura preparada, no implementado).
- Agrupamiento inteligente de comandas por oleadas de pedido en una misma mesa.
- Modo offline completo con sincronización diferida (el MVP puede contemplar
  degradación básica, pero la sincronización robusta offline-first es features
  de una fase posterior — se documenta como decisión pendiente en 02_ARCHITECTURE).

Cualquier idea nueva que surja durante el desarrollo y no sea indispensable para
operar el restaurante real se agrega a esta lista, no al MVP.

---

## 3. Principio de integración (no negociable)

Ninguna funcionalidad se construye aislada. Ejemplo obligatorio de trazabilidad
extremo a extremo:

```
VENTA DE PRODUCTO CON RECETA
  → detalle de venta
  → receta vigente del producto (versión)
  → cálculo de consumo de cada ingrediente
  → movimiento de inventario tipo CONSUMO_RECETA (uno por ingrediente)
  → actualización de costo de venta (COGS) de esa línea
  → margen bruto de la línea
  → agregación en reportes de rentabilidad y food cost
```

```
RECEPCIÓN DE COMPRA
  → orden de compra (opcional) → recepción
  → movimiento de inventario tipo COMPRA
  → recálculo de costo promedio ponderado del insumo
  → propagación de costo a recetas que usan ese insumo (costo teórico)
  → cuenta por pagar al proveedor
```

---

## 4. Reglas de negocio críticas — inventario y ventas

Esta sección responde explícitamente a la instrucción de no descontar stock
solo "porque se agregó al carrito".

| Evento | ¿Descuenta inventario? | Regla |
|---|---|---|
| Producto agregado al carrito (aún no enviado a cocina) | No | Es un estado transitorio, sin compromiso de negocio. |
| Ítem enviado a comanda (impreso/enviado al KDS) | **Sí** | Este es el evento de negocio que dispara el consumo real, porque desde este momento la cocina ya inicia preparación y compromete insumos. |
| Ítem cancelado en comanda **antes** de iniciar preparación (`NUEVO`) | Sí, se revierte | Movimiento de reversa (`AJUSTE_POSITIVO` referenciando el consumo original). Requiere permiso y motivo obligatorio. |
| Ítem cancelado **durante o después** de preparación (`EN_PREPARACION` en adelante) | No se revierte automáticamente | Se considera merma operativa; requiere decisión explícita del usuario con permiso (¿se registra como merma o se repone a stock si el insumo no se usó?). Ver 4.1. |
| Venta modificada (se agregan ítems) | Sí, para los ítems nuevos | Sigue la misma regla que un ítem nuevo. |
| Venta modificada (se quita un ítem ya entregado) | No | Un ítem entregado no se "destock-ea" solo por editarse la venta; requiere flujo de devolución/nota de crédito. |
| Devolución de producto ya entregado | Depende | Si el producto es reutilizable (ej. bebida sin abrir) puede reingresar a stock; si es un plato preparado, se registra como merma. Se define caso a caso mediante un flag en el motivo de devolución. |
| Venta anulada **después del cierre de caja/turno** | No se permite anular directamente | Debe generar una operación de ajuste posterior con doble validación (rol GERENTE/ADMIN), nunca reescribir la venta original. Queda auditado. |

### 4.1 Resuelto — decisión oficial confirmada tras revisión de Fase 0
Cuando se cancela un ítem `EN_PREPARACION` en adelante, el sistema **no**
revierte stock automáticamente. Se abre una decisión explícita y obligatoria:

```
Cancelar producto
¿Por qué? (catálogo cancellation_reasons, no texto libre salvo "Otro")
( ) Producto preparado / insumos utilizados
( ) Producto cancelado pero insumos recuperables
( ) Error de preparación
( ) Otro

[Cancelar y registrar merma]   → requiere permiso de ajuste de inventario
[Cancelar y devolver insumos]  → requiere permiso de ajuste de inventario
[Volver]
```

Ambas acciones quedan restringidas por rol: GARZÓN puede iniciar la
cancelación pero no decidir el destino del insumo; esa decisión requiere
GERENTE, BODEGA o ADMIN. Si se registra merma, genera un movimiento tipo
`MERMA` referenciando el motivo del catálogo. Si se devuelve inventario,
genera un movimiento tipo `AJUSTE_POSITIVO` referenciando el movimiento de
consumo original (reversa trazable, nunca edición del movimiento original).

---

## 5. Módulos y requerimientos funcionales

### 5.1 CORE
- Empresas, locales, usuarios, roles, permisos, configuración general.
- Un usuario pertenece a una empresa; puede tener acceso a uno o más locales
  según rol.
- Configuración por local: moneda, zona horaria, métodos de pago habilitados,
  numeración de mesas, estaciones de cocina.

### 5.2 PRODUCTOS
- Categorías (jerárquicas, ej. Entradas > Fríos).
- Productos con o sin receta asociada.
- Ingredientes (insumos) con unidad de medida base.
- Modificadores (ej. "sin cebolla", "extra queso") con impacto opcional en
  receta y precio.
- Variantes (ej. tamaño de bebida) como productos vinculados o dimensión del
  mismo producto — **decisión de modelado a definir en 03_DATABASE**.
- Disponibilidad por local y por horario (ej. menú de almuerzo vs cena).

### 5.3 POS
- Flujo de garzón: mesa → productos → modificadores → comentario → enviar
  comanda → seguir agregando → precuenta → dividir cuenta → cobrar.
- Mostrador y delivery como modalidades de venta sin mesa asociada.
- Carrito con edición previa al envío a cocina.
- Descuentos y propinas configurables por rol (quién puede aplicar descuentos).
- División de cuenta por comensal o por ítem.

### 5.4 COCINA / KDS
- Estados: `NUEVO → RECIBIDO → EN_PREPARACION → LISTO → ENTREGADO`, más
  `CANCELADO`.
- Ruteo por estación (cocina, barra, despacho, otras configurables).
- Timestamps por transición de estado (para medir tiempos de preparación reales).
- Prioridad visual por tiempo de espera (alerta si excede umbral configurado).

### 5.5 CAJA
- Apertura de turno con fondo inicial.
- Registro de ventas, ingresos y egresos durante el turno.
- Cierre con efectivo esperado vs contado, diferencia registrada.
- Auditoría de cada movimiento de caja (usuario, hora, monto, motivo).
- Multi-medio de pago por venta (ej. parte efectivo, parte tarjeta).

### 5.6 INVENTARIO
- Modelo de movimientos inmutable (ver regla en sección 4 y detalle técnico en
  02_ARCHITECTURE / 03_DATABASE): nunca se sobrescribe `stock`, siempre se
  inserta un movimiento y se recalcula.
- Tipos de movimiento: `COMPRA, VENTA_CONSUMO_RECETA, MERMA, AJUSTE_POSITIVO,
  AJUSTE_NEGATIVO, INVENTARIO_FISICO, DEVOLUCION_COMPRA, DEVOLUCION_VENTA,
  TRANSFERENCIA`.
- Stock mínimo por insumo con alertas.
- Conteo físico periódico con conciliación contra el sistema (genera ajustes).

### 5.7 RECETAS
- Ingredientes con cantidad, unidad, y flag de "descontable" vs "opcional".
- Rendimiento y merma normal de preparación (ej. limpieza de verdura pierde
  10% de peso) para que el costo teórico sea realista.
- Versionado: cambiar una receta no debe alterar el costo histórico de ventas
  ya realizadas con la versión anterior.
- Cálculo automático de costo receta, precio sugerido según margen objetivo,
  margen $ y margen %.

### 5.8 COMPRAS
- Proveedores con datos de contacto y condiciones.
- Orden de compra → recepción parcial o total → actualización de stock y costo.
- Vínculo con cuentas por pagar (sin construir un módulo contable completo en
  el MVP — se registra el pasivo, no se construye libro contable).

### 5.9 REPORTES (ver detalle de preguntas de negocio en sección 7)

### 5.10 FISCAL — decisión oficial confirmada tras revisión de Fase 0
GastroERP **no emitirá boletas ni facturas en el MVP**, ni directo ni vía
proveedor externo. El cobro se realiza en el medio externo correspondiente
(POS bancario, transferencia, efectivo) y GastroERP solo **registra el cobro**
como dato interno (medio de pago, monto, terminal, número de operación,
código de autorización, referencia de transferencia). El comprobante fiscal lo
emite el sistema externo del restaurante. El adaptador `FiscalProvider`
descrito en 02_ARCHITECTURE queda como `FUTURE_FEATURE` pura — no se diseña
en detalle ni se construye andamiaje para ella en esta etapa.

### 5.11 Separación obligatoria: Venta / Cobro / Conciliación
Confirmado como regla oficial del proyecto tras la revisión de Fase 0. Son
tres conceptos distintos y no deben mezclarse en una sola entidad:

- **Venta:** qué consumió/pidió el cliente (`orders` + `order_items`).
- **Cobro:** cómo fue pagada esa venta (`payments`). Una venta puede tener
  varios cobros (pago dividido, pago parcial).
- **Conciliación:** si el dinero efectivamente apareció en caja/POS/banco
  (`payment_reconciliations`). Un cobro puede quedar pendiente de conciliar,
  conciliado, o con diferencia detectada.

El estado de "¿está pagada la venta?" se **calcula** a partir de los cobros
asociados; no se almacena como un campo independiente de `orders` para evitar
que ambos datos se desincronicen (ver corrección técnica en 03_DATABASE.md).

---

## 6. Roles iniciales y matriz de permisos (borrador)

| Rol | Alcance típico |
|---|---|
| ADMIN | Todo, incluida configuración de empresa y usuarios. |
| GERENTE | Todo dentro de un local: reportes, costos, cierres, anulaciones post-cierre. |
| CAJERO | Cobro, apertura/cierre de su turno, aplicar descuentos configurados. |
| GARZÓN | Tomar pedidos, enviar comandas, ver estado de mesas. |
| COCINA | Ver y actualizar estado de comandas en su estación. |
| BODEGA | Registrar compras, recepciones, ajustes de inventario, conteos físicos. |

Acciones sensibles que **siempre** quedan auditadas (usuario, fecha, valor
anterior, valor nuevo): anular venta, modificar venta cerrada, aplicar
descuento, eliminar producto, modificar receta, ajustar inventario, modificar
costos, cerrar caja, eliminar movimientos (soft delete únicamente, nunca
borrado físico de estos registros).

---

## 7. Preguntas de negocio que el sistema debe poder responder

Directamente tomadas de tu especificación y confirmadas como estándar de
industria por la investigación:

1. ¿Cuánto vendí hoy / por hora / por producto?
2. ¿Cuál es mi producto más vendido vs. más rentable? (son preguntas distintas)
3. ¿Cuál fue mi costo de venta (COGS) y mi margen, real vs. teórico?
4. ¿Cuánto debería tener en inventario según el sistema vs. cuánto tengo
   realmente? (varianza — reporte diferenciador, ver 1.4)
5. ¿Cuánto desperdicié (mermas) y por qué motivo?
6. ¿Cuánto dinero debería haber en caja vs. cuánto hay realmente?
7. ¿Cuál fue mi ticket promedio?
8. ¿Cuál es mi food cost % del período?

---

## 8. Definición de "terminado" (Definition of Done) por funcionalidad

Una funcionalidad se considera terminada solo si cumple **todo** lo siguiente,
tal como definiste:
1. Funciona según el flujo especificado.
2. Tiene validaciones de entrada y reglas de negocio aplicadas.
3. Tiene manejo de errores explícito (no excepciones no controladas).
4. Está integrada con los módulos que dependen de ella (ej. venta con receta
   realmente genera movimiento de inventario, no solo en teoría).
5. Tiene tests automatizados que cubren el caso feliz y al menos los bordes
   críticos de negocio (cancelación, reversa, permisos).
6. Está documentada (qué hace, qué reglas aplica, qué endpoints expone).
7. No rompe funcionalidad previa (se valida con la suite de tests completa).

---

## 9. Próximos pasos

1. Validar contigo los hallazgos de la sección 1 y las decisiones propuestas
   (offline, descuento de stock en envío a comanda, módulo fiscal desacoplado).
2. Resolver la pregunta abierta de la sección 4.1.
3. Continuar con `02_ARCHITECTURE.md` (ya incluido en esta entrega) y
   `03_DATABASE.md` (ya incluido en esta entrega).
4. Solo después de tu validación de estos tres documentos, se inicia la Fase 1
   real de arquitectura ejecutable.
