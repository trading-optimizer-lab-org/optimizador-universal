# Optimizador universal

Este repositorio permite comprobar el comportamiento del optimizador en Ubuntu y Windows con datos sintéticos. Las pruebas usan Python 3.12 y su biblioteca estándar.

## Primer uso

Ejecuta estos comandos desde el repositorio. La calibración elige entre dos estrategias de análisis de fuentes Python y conserva la más rápida solo si ofrece resultados idénticos en el corpus de control. La demostración optimiza el tamaño de una función y comprueba su comportamiento.

```sh
python optimizador/automejora.py
python optimizador/demo.py
python optimizador/auto.py memoria
python optimizador/auto.py plan ../mi-proyecto
```

Para analizar varios proyectos juntos, usa `python optimizador/iniciar.py ../uno ../dos`. Añade `--ejecutar` para iniciar campañas con las pruebas detectadas en proyectos de confianza. También puedes pasar `--perfil ruta/perfil.json`. La primera ejecución calibra el analizador si no existe un resultado compatible. La salida de iniciar.py devuelve cero únicamente cuando todas las campañas han generado mejoras verificadas.

El plan solo inspecciona el proyecto. El archivo de campaña sí ejecuta comandos. Usa exclusivamente proyectos, generadores y perfiles de confianza en un entorno desechable y sin credenciales. Las carpetas temporales separan archivos, pero los procesos conservan los permisos y las variables del usuario. No ejecutes propuestas de terceros en tu sesión de trabajo.

## Campañas

Guarda un JSON como el siguiente junto a las carpetas de los proyectos y ejecuta `python optimizador/ciclo.py ruta/campanas.json`. Las rutas de cada proyecto son relativas al archivo de campaña. El perfil `"auto"` usa las pruebas detectadas y mide la duración de la primera. Este ejemplo sustituye ese perfil por una prueba de comportamiento y una medición específicas.

```json
[
  {
    "ruta": "mi-proyecto",
    "perfil": {
      "editar": ["src/**/*.py"],
      "proteger": ["src/referencia.py"],
      "pruebas": [["{python}", "-m", "unittest", "discover"]],
      "medir": ["{python}", "benchmark.py"],
      "pares": 5,
      "reglas": {
        "tiempo_ms": {"direccion":"min","objetivo":true,"minimo":5,"tolerancia":2}
      }
    }
  }
]
```

La copia y la huella de versión usan la misma selección. En Git incluyen archivos seguidos y nuevos sin ignorar. Se omiten enlaces, memoria local, cachés, artefactos y nombres habituales de credenciales. Estos filtros no detectan secretos incrustados. El proyecto debe poder ejecutarse en una carpeta nueva. Usa `preparar` con una lista de comandos para restaurar dependencias y `final` para comprobaciones adicionales de cierre. Para un solo perfil también sirve `python optimizador/auto.py optimizar ../mi-proyecto --config perfil.json`, con el objeto interior de perfil.

Para medir otras magnitudes usa `"json": true`. El comando de medición debe imprimir un objeto de números no negativos con los nombres de las reglas. Solo una regla será objetivo. Las demás protegen magnitudes como precisión, uso de memoria o tamaño. Elige min o max según corresponda. Los umbrales son porcentajes. Una mayoría debe alcanzar la mejora mínima y ningún par puede retroceder más allá de la tolerancia. No se calcula cambio porcentual desde cero hacia un valor distinto.

El motor prueba propuestas en copias separadas, alterna el orden de medición y vuelve a comprobar el conjunto frente al original. Conserva como máximo una propuesta por archivo en una campaña. Las reglas integradas cubren patrones concretos de Python y JavaScript. Para otros lenguajes, añade al perfil un comando `generador` que imprima una lista JSON de objetos con nombre, archivo relativo y contenido UTF-8 completo. La herramienta opcional `agente.py --objetivo "..." --archivo src/ejemplo.rs` envía los archivos indicados a la CLI de Codex y requiere autorización para compartirlos. Usa una ruta absoluta al script en el perfil. Revisa las exclusiones y protege también los archivos de evaluación específicos del proyecto.

Los informes y parches quedan en `~/.optimizador/campanas`. El informe distingue ausencia de propuestas, resultados inconclusos, errores y mejoras. El parche se genera únicamente tras aceptación final. Los originales permanecen intactos. Si estableces `entorno` con una versión que identifique tus dependencias y configuración externas, se omiten rechazos idénticos. Actualízala si esas entradas cambian. Todos los participantes deben compartir el mismo almacén para coordinar mediciones y aprovechar el aprendizaje local.

## PROBADOR 2.0 y los dos chats

El chat actual actúa como director. El desarrollador es un segundo chat visible de Orca, reutilizado por carpeta. La inspección no abre chats. El primer encargo sí abre uno en un espacio de trabajo que ya exista en Orca. Los subagentes de investigación y validación se mantienen fuera de las pestañas principales.

```sh
python optimizador/director.py plan ../producto
python optimizador/director.py avanzar ../producto --perfil ../perfil.json
python optimizador/director.py estado ../producto
```

El director prepara un archivo de confianza fuera del proyecto con este formato mínimo y adapta el propósito, los recorridos y los comandos al producto.

```json
{
  "objetivo": "Optimizar las búsquedas conservando todos los resultados correctos",
  "proposito": "Encontrar documentos por su contenido",
  "flujos": ["buscar", "sin-resultados", "privacidad", "navegacion", "importar"],
  "pruebas": [["{python}", "-m", "unittest", "discover"]],
  "referencias": [],
  "publicas": []
}
```

Las referencias opcionales son nombres públicos de GitHub con formato propietario/repositorio. El análisis compara temas de los README y genera hipótesis, no conclusiones sobre superioridad. Las pruebas públicas opcionales usan el formato de acciones descrito más abajo. Solo se ejecutan flujos previamente revisados. La copia privada se comprueba localmente.

Una primera llamada a avanzar prepara el plan, envía el objetivo y espera la respuesta del turno correspondiente antes de ejecutar los controles. Un nuevo encargo se envía al mismo chat mediante avanzar con --orden. Una interrupción durante el envío deja ENVIANDO. Recupera el mensaje confirmado con recoger y, si falta el identificador, --chat. No se repite una operación dudosa. Si no consta recepción, inspecciona el historial antes de decidir cómo continuar.

La fase CONTROLADO requiere que el director investigue las áreas aplicables, compruebe las evidencias y complete el archivo revision.json indicado en la salida. Cada resultado necesita estado pasa y evidencia concreta. Las exclusiones deben estar justificadas. Una puntuación opcional usa antes y despues de 0 a 100 y evidencia_antes. Los problemas y mejoras materiales pendientes impiden cerrar. Los textos de evidencia requieren comprobación independiente.

Con el kit local de PROBADOR, revisar abre una ronda y devuelve el encargo para un probador nuevo sin historial compartido. El kit es externo al repositorio público. Indica --control con la ruta de control.mjs cuando esté en otra ubicación. El director usa vincular con --agente e ID real y después recibir. Tras CONFIRMAR repite con otro probador. APROBADO requiere dos comprobaciones independientes sobre la misma versión y recibos válidos. Si hay fallos, el director precisa la corrección con --orden. El motor no da el proyecto por aprobado solo porque hayan terminado los procesos.

La orden vigilar espera un cambio estable de una versión aprobada y activa una nueva revisión. Solo funciona mientras siga ejecutándose. La orden exportar crea una nota de resultados agregados para memoria local. El programa no instala servicios ni modifica el inicio del equipo.

## Comprobación local

Desde la raíz del repositorio, ejecuta ambos comandos con Python 3.12.

```sh
python -m compileall -q optimizador
python -m unittest discover -s optimizador -v
```

El primer comando comprueba la sintaxis. El segundo descubre los archivos `test_*.py` y muestra el resultado de cada prueba.

## GitHub Actions

Los cambios del motor y del flujo se verifican al entrar en main o al abrir una propuesta de cambio. Para ejecutar la verificación bajo demanda, ve a **Actions → Evaluar optimizador → Run workflow** y selecciona la rama revisada. El flujo ejecuta los mismos comandos en dos máquinas independientes y compara las estrategias de análisis. El resumen muestra el estado de cada comprobación por sistema operativo.

Los registros son públicos. Usa solo casos sintéticos y evita incluir datos privados o credenciales en las pruebas y sus mensajes. El flujo solo necesita permiso de lectura del contenido del repositorio y no requiere configurar secretos.

Los tiempos de estas máquinas sirven para conocer la duración de las pruebas en GitHub. Para evaluar el rendimiento de tu equipo, realiza las mediciones en local.

## Reparto entre máquinas

Cada tarea de ciclo.py puede declarar una comprobación independiente con `acciones`. Indica repo, workflow, ref, portable, local_s, remoto_s y, opcionalmente, cola_local_s. Usa únicamente flujos de pruebas revisados y ramas públicas de la organización admitida. El motor envía el nombre de la rama y utiliza las entradas predeterminadas. Requiere gh autenticado. Compara los tiempos previstos, aprende de la mediana de hasta cinco ejecuciones satisfactorias y da preferencia al trabajo remoto cuando el equipo está saturado. Los trabajos públicos distintos se lanzan en paralelo y se comparte la espera de los idénticos.

Si la ruta elegida es local, ciclo.py ejecuta los comandos de la lista `local` en la carpeta indicada bajo el bloqueo compartido. Si faltan, registra la comprobación como pendiente. Con `portable: false` se fuerza la ruta local. La comprobación remota valida exclusivamente el commit público, nunca una variante privada. El motor no sube código, no fusiona cambios y no envía parches a GitHub.
