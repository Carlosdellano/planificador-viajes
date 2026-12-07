import csv
import time
import requests
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from socket import *


def abrir_navegador():
    # Chrome con ventana: las webs no dejan entrar a un navegador sin ventana
    driver = webdriver.Chrome()
    driver.implicitly_wait(0)
    return driver


def esperar(driver, condicion, segundos=40):
    # Espera hasta que se cumpla la condición
    wait = WebDriverWait(driver, timeout=segundos)
    wait.until(condicion)


def pulsar_si_existe(driver, xpath):
    # Pulsa el primer elemento visible que cumpla el XPath; si no hay ninguno, sigue
    for elemento in driver.find_elements(By.XPATH, xpath):
        if elemento.is_displayed():
            try:
                elemento.click()
            except Exception:
                pass
            return True
    return False


def aceptar_cookies(driver):
    pulsar_si_existe(driver, "//button[contains(., 'Aceptar')]")


def quitar_acentos(texto):
    for con, sin in [("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ü", "u"), ("ñ", "n")]:
        texto = texto.replace(con, sin)
    return texto


def limpiar_precio(texto):
    # '1.114 €' -> 1114.0 ; '410,50 €' -> 410.5 ; sin número -> None
    texto = "".join(texto.replace("€", "").split())
    texto = texto.replace(".", "").replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return None


def buscar_codigo(ciudad, tipo):
    # Devuelve el código de la ciudad (lo usa eDreams), la lista de sus aeropuertos (la usa Vueling)
    # y el país (lo usa Airbnb para no confundir ciudades)
    url = ("https://www.edreams.es/frontend-home/service/geo/itinerary/autocomplete;"
           f"searchWord={ciudad};departureOrArrival={tipo};locale=es_ES;product=FLIGHT")
    respuesta = requests.get(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "es-ES"})
    respuesta.raise_for_status()
    datos = respuesta.json()
    if len(datos) == 0:
        return None, [], ""
    codigo = datos[0]["iata"]
    aeropuertos = [lugar["iata"] for lugar in datos[0]["relatedLocations"] if lugar["type"] == "AIRPORT"]
    if len(aeropuertos) == 0:
        aeropuertos = [codigo]
    return codigo, aeropuertos, datos[0]["country"]


def obtener_codigos(origen, destino):
    try:
        codigo_origen, aeropuertos_origen, pais_origen = buscar_codigo(origen, "DEPARTURE")
        codigo_destino, aeropuertos_destino, pais_destino = buscar_codigo(destino, "ARRIVAL")
        return codigo_origen, aeropuertos_origen, codigo_destino, aeropuertos_destino, pais_destino
    except Exception as e:
        print("No se pudieron obtener los códigos de aeropuerto:", str(e).split("\n")[0])
        return None, [], None, [], ""


def buscar_edreams(codigo_origen, codigo_destino, ida, vuelta):
    resultados = []
    driver = abrir_navegador()
    url = (f"https://www.edreams.es/travel/#results/type=R;from={codigo_origen};to={codigo_destino}"
           f";dep={ida};ret={vuelta};adults=1;children=0;infants=0")
    try:
        driver.get(url)
        esperar(driver, lambda d: "\nIDA\n" in d.find_element(By.TAG_NAME, "body").text)
        aceptar_cookies(driver)

        # Ordenar por precio: por defecto eDreams ordena por "Mejor" y los más baratos no salen
        pulsar_si_existe(driver, "//*[normalize-space(text())='Más barato']")
        time.sleep(2)

        # Quitar los trenes para que solo salgan vuelos. Si un aviso tapa el filtro
        # (botón 'Entendido'), se cierra y se vuelve a intentar.
        for intento in range(3):
            trenes = driver.find_elements(By.CSS_SELECTOR, '[data-testid="transport_type_checkbox_TRAIN"]')
            if len(trenes) == 0 or not trenes[0].is_selected():
                break
            pulsar_si_existe(driver, "//*[normalize-space(text())='Trenes']")
            time.sleep(1)
            pulsar_si_existe(driver, "//button[contains(., 'ENTENDIDO') or contains(., 'Entendido')]")
        time.sleep(3)                                  # deja que se actualicen los resultados

        # Cada resultado empieza por la palabra IDA
        texto = driver.find_element(By.TAG_NAME, "body").text
        bloques = texto.split("\nIDA\n")[1:]
        for bloque in bloques:
            lineas = bloque.split("\n")
            compania = lineas[0].replace("·", "").strip()
            horas = [l for l in lineas if len(l) == 5 and l[2] == ":"]
            precios = [l for l in lineas if l.endswith("€")]
            if len(horas) >= 4 and len(precios) > 0:
                resultados.append({
                    "web": "eDreams", "tipo": "vuelo", "nombre": compania,
                    "ida": horas[0] + "-" + horas[1], "vuelta": horas[2] + "-" + horas[3],
                    "precio": precios[0],
                })
    except Exception as e:
        print("eDreams: error durante la búsqueda:", str(e).split("\n")[0])
    finally:
        driver.quit()
    return resultados


def buscar_vueling(codigo_origen, codigo_destino, ida, vuelta):
    tramos = []
    driver = abrir_navegador()
    url = (f"https://tickets.vueling.com/booking/flightSearch?o={codigo_origen}&d={codigo_destino}"
           f"&dd={ida}&rd={vuelta}&adt=1&chd=0&inf=0&c=es-ES&cur=EUR&b=1")
    try:
        driver.get(url)
        aceptar_cookies(driver)
        esperar(driver, lambda d: len(d.find_elements(By.TAG_NAME, "vy-flight-selector")) > 0, 20)

        # Cada tramo es una etiqueta <vy-flight-selector> con la ruta y las horas en sus atributos
        for vuelo in driver.find_elements(By.TAG_NAME, "vy-flight-selector"):
            precios = vuelo.find_elements(By.CLASS_NAME, "vy-price_container")
            if len(precios) > 0:
                salida = vuelo.get_attribute("data-departure-date")
                llegada = vuelo.get_attribute("data-arrival-date")
                tramos.append({
                    "sale_de": vuelo.get_attribute("data-departure-route"),
                    "horario": salida[11:16] + "-" + llegada[11:16],
                    "precio": precios[0].text,
                })
    except Exception as e:
        print("Vueling: error durante la búsqueda:", str(e).split("\n")[0])
    finally:
        driver.quit()

    # Combinar cada tramo de ida (sale del origen) con cada tramo de vuelta (sale del destino)
    resultados = []
    for tramo_ida in tramos:
        if tramo_ida["sale_de"] != codigo_origen:
            continue
        for tramo_vuelta in tramos:
            if tramo_vuelta["sale_de"] != codigo_destino:
                continue
            precio_ida = limpiar_precio(tramo_ida["precio"])
            precio_vuelta = limpiar_precio(tramo_vuelta["precio"])
            if precio_ida is not None and precio_vuelta is not None:
                suma = precio_ida + precio_vuelta
                resultados.append({
                    "web": "Vueling", "tipo": "vuelo", "nombre": "Vueling",
                    "ida": tramo_ida["horario"], "vuelta": tramo_vuelta["horario"],
                    "precio": f"{suma:.2f}".replace(".", ",") + " €",
                })
    return resultados


def leer_alojamientos(driver, selector_tarjeta, selector_titulo, selector_precio, separador, web):
    # Recorre las tarjetas de resultados y lee el título y el precio de cada una.
    # Si la web recarga las tarjetas mientras se leen, da error y se vuelve a leer (hasta 3 veces).
    for intento in range(3):
        try:
            resultados = []
            for tarjeta in driver.find_elements(By.CSS_SELECTOR, selector_tarjeta):
                titulos = tarjeta.find_elements(By.CSS_SELECTOR, selector_titulo)
                precios = tarjeta.find_elements(By.CSS_SELECTOR, selector_precio)
                if len(titulos) == 0 or len(precios) == 0:
                    continue
                texto = " ".join(precios[0].text.split())
                if separador not in texto:
                    continue                           # no es el precio total de la estancia
                # El precio son las dos últimas palabras antes del separador: '365 €'
                precio = " ".join(texto.split(separador)[0].split()[-2:])
                resultados.append({
                    "web": web, "tipo": "alojamiento", "nombre": titulos[0].text,
                    "ida": "", "vuelta": "", "precio": precio,
                })
            return resultados
        except Exception:
            time.sleep(2)
    return []


def buscar_airbnb(destino, ida, vuelta, personas):
    # Airbnb no ordena por precio, sino por "recomendados". Para que salgan los más baratos se busca
    # con un precio máximo por noche (price_max) bajo y, si salen menos de 10 alojamientos, se sube.
    resultados = []
    driver = abrir_navegador()
    lugar = destino.replace(", ", "--").replace(",", "--").replace(" ", "-")
    try:
        for precio_maximo in [30, 45, 60, 90, 0]:         # 0 = sin precio máximo
            url = f"https://www.airbnb.es/s/{lugar}/homes?checkin={ida}&checkout={vuelta}&adults={personas}"
            if precio_maximo > 0:
                url += f"&price_max={precio_maximo}"
            driver.get(url)
            aceptar_cookies(driver)
            try:
                # Esperar a que haya al menos 5 alojamientos con precio
                esperar(driver, lambda d: len(d.find_elements(
                    By.CSS_SELECTOR, "[data-testid='card-container'] [data-testid='price-availability-row']")) >= 5, 15)
            except Exception:
                pass                                   # seguimos con lo que haya cargado
            time.sleep(2)
            resultados += leer_alojamientos(driver,"[data-testid='card-container']",
                                            "[data-testid='listing-card-title']",
                                            "[data-testid='price-availability-row']", " en total", "Airbnb")
            if len(resultados) >= 10:
                break
    except Exception as e:
        print("Airbnb: error durante la búsqueda:", str(e).split("\n")[0])
    finally:
        driver.quit()
    return resultados


def buscar_hometogo(destino, ida, vuelta, personas):
    resultados = []
    driver = abrir_navegador()
    noches = (datetime.strptime(vuelta, "%Y-%m-%d") - datetime.strptime(ida, "%Y-%m-%d")).days
    ciudad = quitar_acentos(destino.split(",")[0].strip().lower()).replace(" ", "-")
    url = f"https://www.hometogo.es/{ciudad}/?arrival={ida}&duration={noches}&adults={personas}"
    try:
        driver.get(url)
        aceptar_cookies(driver)
        try:
            # Esperar a que haya al menos 5 alojamientos con precio
            esperar(driver, lambda d: len(d.find_elements(
                By.CSS_SELECTOR, "[data-test='offer-card'] [data-test='price']")) >= 5, 30)
        except Exception:
            pass                                       # seguimos con lo que haya cargado
        time.sleep(2)
        resultados = leer_alojamientos(driver,"[data-test='offer-card']",
                                       "[data-test='offer-heading']",
                                       "[data-test='price']", " por ", "HomeToGo")
        if len(resultados) == 0:
            print("HomeToGo: no se ha podido leer ningún alojamiento.")
    except Exception as e:
        print("HomeToGo: error durante la búsqueda:", str(e).split("\n")[0])
    finally:
        driver.quit()
    return resultados


def homogeneizar(resultados, personas):
    # Devuelve filas [precio_total, web, tipo, nombre, ida, vuelta, precio] ordenadas por precio total
    limpios = []
    vistos = []
    for r in resultados:
        nombre = " ".join(r["nombre"].split())
        precio = limpiar_precio(r["precio"])
        if nombre == "" or precio is None:
            continue                                   # fila sin datos: se descarta
        clave = [r["web"], nombre, r["ida"], r["vuelta"], precio]
        if clave in vistos:
            continue                                   # fila repetida: se descarta
        vistos.append(clave)
        if r["tipo"] == "vuelo":
            precio_total = precio * personas           # el precio de un vuelo es por persona
        else:
            precio_total = precio
        limpios.append([precio_total, r["web"], r["tipo"], nombre, r["ida"], r["vuelta"], precio])
    limpios.sort()                                     # de más barato a más caro
    return limpios


def guardar_csv(filas, nombre_fichero):
    with open(nombre_fichero, "w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f, delimiter=";")
        escritor.writerow(["web", "tipo", "nombre", "ida", "vuelta", "precio", "precio_total"])
        for precio_total, web, tipo, nombre, ida, vuelta, precio in filas:
            escritor.writerow([web, tipo, nombre, ida, vuelta, precio, precio_total])
    print(f"Resultados guardados en {nombre_fichero} ({len(filas)} filas)")


def euros(importe):
    return f"{importe:.2f}".replace(".", ",") + " €"


def fecha_dd_mm_aaaa(fecha):
    anyo, mes, dia = fecha.split("-")
    return f"{dia}/{mes}/{anyo}"


def mostrar(titulo, filas):
    print(f"\n=== {titulo}: {len(filas)} resultados (los 10 más baratos) ===")
    for precio_total, web, tipo, nombre, ida, vuelta, precio in filas[:10]:
        if tipo == "vuelo":
            print(f"{euros(precio_total)} | {web} | {nombre} | Ida {ida} | Vuelta {vuelta} | {euros(precio)} por persona")
        else:
            print(f"{euros(precio_total)} | {web} | {nombre}")


def elegir_plan(vuelos, alojamientos):
    # Las listas están ordenadas de más barata a más cara: la primera de cada una es la más barata
    if len(vuelos) == 0 or len(alojamientos) == 0:
        return None
    return [vuelos[0], alojamientos[0], vuelos[0][0] + alojamientos[0][0]]


def texto_resultados(titulo, filas):
    # Igual que mostrar() del Entregable 3, pero devuelve el texto para enviárselo al cliente
    lineas = [f"=== {titulo}: {len(filas)} resultados (los 10 más baratos) ==="]
    for precio_total, web, tipo, nombre, ida, vuelta, precio in filas[:10]:
        if tipo == "vuelo":
            lineas.append(f"{euros(precio_total)} | {web} | {nombre} | Ida {ida} | Vuelta {vuelta} | {euros(precio)} por persona")
        else:
            lineas.append(f"{euros(precio_total)} | {web} | {nombre}")
    return "\n".join(lineas)


def planificar(origen, destino, ida, vuelta, personas, presupuesto):
    # Hace la búsqueda completa y devuelve el texto que se envía al cliente
    ciudad_origen = origen.split(",")[0].strip()
    ciudad_destino = destino.split(",")[0].strip()

    # 1. Códigos de aeropuerto
    print("Buscando los códigos de aeropuerto...")
    codigo_origen, aeropuertos_origen, codigo_destino, aeropuertos_destino, pais_destino = obtener_codigos(ciudad_origen, ciudad_destino)

    # 2. Vuelos
    vuelos = []
    if codigo_origen is None or codigo_destino is None:
        print("No se ha encontrado el aeropuerto de alguna de las ciudades; se sigue sin vuelos.")
    else:
        print(f"Ciudades: {codigo_origen} - {codigo_destino} | Aeropuertos: {aeropuertos_origen} - {aeropuertos_destino}")
        print("Buscando vuelos en eDreams...")
        vuelos = buscar_edreams(codigo_origen, codigo_destino, ida, vuelta)
        print("Buscando vuelos en Vueling...")
        vuelos_vueling = []
        for aeropuerto_origen in aeropuertos_origen:
            for aeropuerto_destino in aeropuertos_destino:
                if len(vuelos_vueling) == 0:       # se prueba el siguiente aeropuerto solo si no ha salido nada
                    vuelos_vueling = buscar_vueling(aeropuerto_origen, aeropuerto_destino, ida, vuelta)
        vuelos += vuelos_vueling

    # 3. Alojamiento
    print("Buscando alojamiento en Airbnb...")
    if "," not in destino and pais_destino != "":
        destino_airbnb = f"{ciudad_destino}, {pais_destino}"   # 'Roma' -> 'Roma, Italia'
    else:
        destino_airbnb = destino
    alojamientos = buscar_airbnb(destino_airbnb, ida, vuelta, personas)
    print("Buscando alojamiento en HomeToGo...")
    alojamientos += buscar_hometogo(destino, ida, vuelta, personas)

    # 4. Filtrado, homogeneización y CSV
    vuelos = homogeneizar(vuelos, personas)
    alojamientos = homogeneizar(alojamientos, personas)
    guardar_csv(vuelos + alojamientos, "resultados_viaje.csv")

    # 5. Texto de la respuesta
    lineas = [f"Viaje: {ciudad_origen} -> {ciudad_destino} | {fecha_dd_mm_aaaa(ida)} - {fecha_dd_mm_aaaa(vuelta)} | {personas} personas",
              "", texto_resultados("Vuelos", vuelos),
              "", texto_resultados("Alojamientos", alojamientos),
              "", "===== PLAN DEL VIAJE ====="]
    plan = elegir_plan(vuelos, alojamientos)
    if plan is None:
        lineas.append("Faltan resultados de vuelos o de alojamiento para calcular el plan.")
    else:
        vuelo, alojamiento, total = plan
        lineas.append(f"Vuelo:        {vuelo[1]} · {vuelo[3]} | Ida {vuelo[4]} | Vuelta {vuelo[5]} -> {euros(vuelo[0])}")
        lineas.append(f"Alojamiento:  {alojamiento[1]} · {alojamiento[3]} -> {euros(alojamiento[0])}")
        lineas.append(f"Coste total:  {euros(total)}")
        lineas.append(f"Presupuesto:  {euros(presupuesto)}")
        if total <= presupuesto:
            lineas.append(f"Entra en el presupuesto. Te sobran {euros(presupuesto - total)}.")
        else:
            lineas.append(f"No entra en el presupuesto: faltan {euros(total - presupuesto)} (es la combinación más barata encontrada).")
    return "\n".join(lineas)


def atender_peticion(recibido):
    # Formato de la petición: BUSCAR;origen;destino;ida;vuelta;personas;presupuesto
    # (fechas en formato AAAA-MM-DD). La respuesta empieza por OK o por ERROR.
    partes = recibido.split(";")
    if len(partes) != 7 or partes[0] != "BUSCAR":
        return "ERROR;Formato: BUSCAR;origen;destino;AAAA-MM-DD;AAAA-MM-DD;personas;presupuesto"
    orden, origen, destino, ida, vuelta, personas, presupuesto = partes
    try:
        datetime.strptime(ida, "%Y-%m-%d")
        datetime.strptime(vuelta, "%Y-%m-%d")
        personas = int(personas)
        presupuesto = float(presupuesto)
    except ValueError:
        return "ERROR;Fechas, personas o presupuesto no válidos"
    if vuelta <= ida or personas <= 0 or presupuesto <= 0:
        return "ERROR;La vuelta debe ser posterior a la ida y los números mayores que cero"
    try:
        return "OK\n" + planificar(origen, destino, ida, vuelta, personas, presupuesto)
    except Exception as e:
        # si algo falla durante la búsqueda, el servidor avisa al cliente y sigue funcionando
        return "ERROR;Fallo durante la búsqueda: " + str(e).split("\n")[0]


# --- Servidor TCP: espera peticiones en el puerto 10000 ---
socket_servidor = socket(AF_INET, SOCK_STREAM)
try:
    socket_servidor.bind(('', 10000))
except OSError:
    print("El puerto 10000 ya está en uso. ¿Hay otro servidor.py abierto?")
    exit()
socket_servidor.listen()
print("Servidor del planificador escuchando en el puerto 10000...")

while True:
    (socket_conexion, direccion) = socket_servidor.accept()
    recibido = socket_conexion.recv(4096)
    recibido = recibido.decode()
    recibido = recibido.rstrip('\r\n')                 # necesario para Telnet
    print(f"\nPetición recibida de {direccion}: {recibido}")

    respuesta = atender_peticion(recibido)

    socket_conexion.send(respuesta.encode())
    socket_conexion.close()                            # al cerrar, el cliente sabe que la respuesta ha terminado
    print("Respuesta enviada al cliente. Esperando otra petición...")
