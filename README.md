# Optimizador universal

Este repositorio permite comprobar el comportamiento del optimizador en Ubuntu y Windows con datos sintéticos. Las pruebas usan Python 3.12 y su biblioteca estándar.

## Comprobación local

Desde la raíz del repositorio, ejecuta ambos comandos con Python 3.12.

```sh
python -m compileall -q optimizador
python -m unittest discover -s optimizador -v
```

El primer comando comprueba la sintaxis. El segundo descubre los archivos `test_*.py` y muestra el resultado de cada prueba.

## GitHub Actions

En **Actions → Evaluar optimizador → Run workflow**, selecciona la rama revisada y confirma la ejecución. El flujo manual ejecuta los mismos comandos en dos máquinas independientes. El resumen muestra el estado de cada comprobación por sistema operativo.

Los registros son públicos. Usa solo casos sintéticos y evita incluir datos privados o credenciales en las pruebas y sus mensajes. El flujo solo necesita permiso de lectura del contenido del repositorio y no requiere configurar secretos.

Los tiempos de estas máquinas sirven para conocer la duración de las pruebas en GitHub. Para evaluar el rendimiento de tu equipo, realiza las mediciones en local.
