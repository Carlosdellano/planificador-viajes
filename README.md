# Planificador de Viajes

Proyecto de la asignatura Adquisición y Transmisión de Datos (ATD), Grado en Ciencia de Datos, UPV. Curso 2026/27.

El programa busca vuelos en **eDreams** y **Vueling** y alojamiento en **Airbnb** y **HomeToGo** para un destino y unas fechas. Limpia los precios, guarda todos los resultados en un CSV y elige el vuelo y el alojamiento más baratos para comprobar si caben en el presupuesto del usuario.

Funciona como **cliente-servidor con sockets TCP**:

- `servidor.py` escucha en el puerto **10000**. Recibe la petición, hace las búsquedas en las cuatro webs, filtra los datos y devuelve el resultado.
- `cliente.py` pide los datos al usuario, envía la petición al servidor y muestra la respuesta.

## Integrantes

| Integrante | Módulo |
|---|---|
| Jorge Piera Murcia | eDreams |
| Enrique Pérez Barceló | Vueling |
| Carlos de Llano García | Airbnb |
| Lucas Enguix Ochando | HomeToGo |

## Requisitos

- Python 3 y Google Chrome instalados.
- Librerías: `pip install -r requirements.txt`

## Cómo ejecutarlo

Abrir dos terminales en la carpeta del proyecto.

1. Terminal 1, el servidor (se deja abierto):
   ```
   python servidor.py
   ```
2. Terminal 2, el cliente:
   ```
   python cliente.py
   ```
   Escribir origen, destino, fechas (DD/MM/AAAA), número de personas y presupuesto. La búsqueda tarda alrededor de un minuto y abre Chrome varias veces.

Para usar un servidor en otro ordenador, cambiar `SERVIDOR = 'localhost'` en `cliente.py` por la IP de ese ordenador.

### Problemas frecuentes

- **«No se puede conectar con el servidor»**: el servidor no está en marcha. Arrancar primero `python servidor.py`.
- **«El puerto 10000 ya está en uso»**: ya hay otro `servidor.py` abierto. Cerrar esa ventana o usar la que ya está abierta.
- **No sale nada de una web**: alguna web puede tardar o cambiar su página; el programa sigue con las demás.

## Mensajes entre cliente y servidor

Petición (texto, campos separados por `;`, fechas AAAA-MM-DD):

```
BUSCAR;Madrid;Roma;2027-01-15;2027-01-19;2;1500.0
```

Respuesta:

- `OK` seguido de los vuelos y alojamientos más baratos y el plan del viaje.
- `ERROR;motivo` si la petición está mal escrita.

El servidor cierra la conexión después de enviar la respuesta. El cliente lee con `recv(4096)` hasta que no llegan más datos.

## Archivos

| Archivo | Contenido |
|---|---|
| `servidor.py` | Servidor TCP, funciones de búsqueda de las cuatro webs, filtrado y CSV |
| `cliente.py` | Cliente TCP: pide los datos, envía la petición y muestra la respuesta |
| `resultados_viaje_ejemplo.csv` | Ejemplo de CSV generado por el servidor (Madrid - Roma) |
| `requirements.txt` | Librerías necesarias |
