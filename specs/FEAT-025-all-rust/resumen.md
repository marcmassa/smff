# FEAT-025 — Todo SMFF en Rust, con un solo cambio

**Lo que falta se hace de nuevo en Rust,** a partir de una página por pieza que dice qué hace y qué reglas protege. No se copia del Python. Las comprobaciones y unos dos tercios del panel ya están en Rust: no se repiten.

## Qué cambia para ti

- Los comandos, tus archivos y todas las funciones del panel siguen igual. Cambian frases y el orden de algunas salidas.
- **Hace falta el programa,** descargado o construido una vez por versión en cada ordenador. Ya no hace falta Python.
- Verificar SMFF entero: 15 minutos como mucho; hoy, 37. Al unir solo se prueba lo que se toca.
- Las seis diferencias que ya aceptaste, con **un añadido: sin el programa tampoco funcionan el resumen de sesión (`brief`) ni el panel.** Antes te dije que sí, porque quedaba Python. Dirán qué orden lo arregla.

## Qué se va y qué queda

| Líneas | Hoy | Después |
|---|---|---|
| Python que reciben los proyectos | 24.848 | 0 |
| Python dentro del panel nuevo | 2.234 | 0 |
| Python de pruebas y comparaciones | 92.145 | 0 |
| Guiones de consola | 2.828 | 500 como mucho |
| Rust | unas 43.000 | de 65.000 a 76.000 |

Las pruebas que queden se ejecutarán con bun. Tus proyectos no lo necesitan.

## Lo que se pierde en la terminal

| Qué | Quién lo echaría de menos |
|---|---|
| Añadir, quitar y listar guías (`add-steering`…) y hooks (`add-hook`…) | Quien lo haga a mano. Un agente edita el archivo |
| Roles de ejemplo: `profile`, `add-agent`, `remove-examples` y su lista | Quien empiece un proyecto sin agente |
| Lista de adaptadores | Casi nadie. La de roles sueltos se queda: las comprobaciones de un proyecto pueden llamarla |
| La pregunta de `--all` sobre qué programas configurar | Quien no los haya elegido antes |
| Resúmenes de registros escritos por otro programa, y palabras propias | Quien lo haya encendido. Viene apagado |
| `release-readiness`, `pilot-validate`, `capabilities` | Solo tú, al publicar la 1.0.0: habrá una lista escrita |
| Las órdenes de `team` | Nadie en los proyectos que se han mirado |

Del panel solo se va la ficha de `team`.

## Cómo se vuelve atrás

- **Un proyecto:** `update-restore`. Sin red y sin instalar Rust. Si el programa no arranca, la misma orden desde la última versión con Python, `gates-python-last`; esa sí necesita Python. Se conserva lo aprobado, unido y cerrado.
- **SMFF:** antes del cambio no hay nada que deshacer. Después, se publica una versión nueva con lo de antes.
- Lo que ya se unió sigue unido.

## Las tres etapas

| Etapa | Fases | Sesiones | Qué ves al acabar |
|---|---|---|---|
| **A.** Pruebas por zonas, filtro y bun | 12 | 16 a 25 | Uniones más cortas y la verificación medida. **A mitad, tú ves la lista de pruebas que se borran** |
| **B.** Lo que falta, en Rust y apagado | 32 | 53 a 79 | Nada nuevo en uso. Cada pieza, comparada en copias de proyectos reales |
| **C.** El cambio | 7 | 12 a 24 | Todo en Rust y sin Python |
| **Total** | **51** | **81 a 128** | |

**Cuenta con unas 110.** De dónde sale:

- **Escribir lo que falta: de 28 a 44 sesiones.** Son unas 10.900 líneas de Python por sustituir. En lo ya hecho, cada una acabó en 3 de Rust y una sesión escribió unas 770: salen 44. La cifra baja supone 2 de Rust y sesiones algo mejores que la mediana del panel.
- **Hacerlo de nuevo no baja la cifra.** Debería dar menos código, pero no se ha medido. Se ahorra en comparar y se gasta en escribir y repasar las páginas.
- **El resto de B:** 4 o 5 para esas páginas, 1 de preparación, 12 a 14 de revisión y 8 a 15 de correcciones.
- **C:** la parte alta cuenta con problemas en Linux, que ya costaron 8 sesiones.
- Los dos planes anteriores sumaban de 101 a 180. Baja porque hay un cambio y no dos, y no se adapta Python que luego se borra.

**Freno:** con 17 fases cerradas se cuenta. Si van más de 33 sesiones, se para y se te dice. Hay otro recuento a mitad de B.

**Pruebas por zonas ya, en la etapa A.** El `integrate` de hoy puede usarlas con unas 15 líneas de Python. Lo recomiendo: es la única excepción a no tocarlo. Sin eso, unas 40 uniones esperarían de 15 a 36 minutos cada una, y no de 4 a 11.

## El precio de un solo cambio

- **No usarás nada de la etapa B hasta el final.** Los fallos que solo salen con el uso saldrán juntos.
- **Si algo falla ese día, costará más saber qué fue.** Por eso cada pieza se compara antes sola, y el cambio entero se prueba en copias.
- **A cambio,** no se escribe código de paso y hay una sola actualización para tus proyectos.

## El riesgo principal

**Que se pierda una regla que solo está en el Python y nadie ha apuntado.** Hay unas 430 líneas que se niegan a hacer algo. Se leen una vez y cada una queda como regla o se descarta con su motivo. En actualizar, encargar, crear, los botones del panel y las comprobaciones, otro agente busca lo que falte. Si algo se fuera a perder y no está aquí, se te pregunta. Puede escaparse alguna regla que no dé ningún mensaje.

## Lo que no se sabe

- Si se llega a 15 minutos: se mide al final de A.
- Cuántas pruebas quedan: lo dirán las listas.
- Si hacerlo de nuevo sale más barato que copiar.
- Cómo van los hooks dentro de una orden real, y un proyecto donde Git no guarda SMFF: se prueban en la etapa C.

**Pasar las pruebas a bun** es razonable, pero no protege más: solo evita que quede Python. Por eso se hace después de recortar.

## Lo que hay que cambiar en FEAT-010

Se aprueba aparte. La lista completa está en `requirements.md`.

- **Se van:** responsables, traspasos, revisión autenticada en GitHub, registros de trabajo y el informe `profile`.
- **Cambian:** un proyecto necesita el programa y no Python; sin él, las comprobaciones se paran. Se prueba en Linux y macOS, sin versiones de Python. La comprobación de versión estable y la tabla de compatibilidad se llevan a mano.
- **Se quedan:** aprobaciones, revisión independiente, estados, actualizaciones y piloto.
