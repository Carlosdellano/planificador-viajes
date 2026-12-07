from socket import *
from datetime import datetime

SERVIDOR = 'localhost'      # dirección IP del ordenador donde está el servidor
PUERTO = 10000


def pedir_texto(mensaje):
    while True:
        texto = input(mensaje).strip().replace(";", " ")    # el ';' separa los campos de la petición
        if texto != "":
            return texto
        print("Escribe el nombre de una ciudad.")


def pedir_fecha(mensaje):
    # Pide una fecha DD/MM/AAAA y la devuelve como AAAA-MM-DD, que es el formato que piden las webs
    while True:
        texto = input(mensaje).strip().replace("-", "/")
        try:
            return datetime.strptime(texto, "%d/%m/%Y").strftime("%Y-%m-%d")
        except ValueError:
            print("Formato no válido. Usa DD/MM/AAAA.")


def pedir_numero(mensaje, tipo):
    while True:
        try:
            numero = tipo(input(mensaje).strip().replace(",", "."))
            if numero > 0:
                return numero
            print("Tiene que ser mayor que cero.")
        except ValueError:
            print("Escribe un número válido.")


# --- 1. Datos del usuario (se piden una sola vez) ---
origen = pedir_texto("¿Desde dónde sales? (ej. Madrid): ")
destino = pedir_texto("¿A dónde quieres ir? (ej. Barcelona): ")
ida = pedir_fecha("Fecha de ida (DD/MM/AAAA): ")
vuelta = pedir_fecha("Fecha de vuelta (DD/MM/AAAA): ")
while vuelta <= ida:
    print("La vuelta tiene que ser posterior a la ida.")
    vuelta = pedir_fecha("Fecha de vuelta (DD/MM/AAAA): ")
personas = pedir_numero("Número de personas: ", int)
presupuesto = pedir_numero("Presupuesto total en euros: ", float)

# --- 2. Enviar la petición al servidor por TCP ---
peticion = f"BUSCAR;{origen};{destino};{ida};{vuelta};{personas};{presupuesto}"
socket_cliente = socket(AF_INET, SOCK_STREAM)
try:
    socket_cliente.connect((SERVIDOR, PUERTO))
except Exception:
    print(f"\nNo se puede conectar con el servidor ({SERVIDOR}, puerto {PUERTO}). ¿Está en marcha servidor.py?")
    exit()
socket_cliente.send(peticion.encode())
print("\nPetición enviada:", peticion)
print("Esperando la respuesta del servidor (tarda alrededor de un minuto)...")

# --- 3. Recibir la respuesta: llega por partes hasta que el servidor cierra la conexión ---
respuesta = b""
while True:
    datos = socket_cliente.recv(4096)
    if len(datos) == 0:
        break
    respuesta += datos
socket_cliente.close()
respuesta = respuesta.decode()

# --- 4. Mostrar el resultado ---
if respuesta[:2] == "OK":
    print("\n" + respuesta[3:])
else:
    print("\nEl servidor ha respondido con un error:", respuesta)
