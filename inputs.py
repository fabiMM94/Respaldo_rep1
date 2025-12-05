from datetime import date
import socket


class InputData:
    key_words = ["EMTP", "EMT", "EMPT"]
    correlatives = [
        "DE04025-22",
        "DE04990-22",
        "DE01370-23",
        "DE02633-25",
        "DE02634-25",
    ]

    initial_date = date(2020, 1, 1)
    final_date = date.today()

    black_list_sent_msg = [
        "DE02631-25",  # SCR
        "DE05310-25",  # Ampliación plazo de respuesta y Planilla Excel actualizada para llenar Ajustes VRT, FRT, Tensión y Frecuencia de las plantas PMGD ERV
        "DE05203-25",  # Ajustes VRT, FRT, Tensión y Frecuencia de las plantas PMGD ERV
        "DE05204-25",  # Ajustes VRT, FRT, Tensión y Frecuencia de las plantas PMGD ERV
        "DE02420-25",  # Requiere información respecto de ajustes en las protecciones de las plantas PMGD ERV.
        "DE02294-25",  # Requiere información respecto de ajustes en las protecciones de las plantas ERV y Sistemas de Almacenamiento
        "DE02119-25",  # Informa limitaciones del despacho producto de eventos que han afectado la seguridad del servicio
        "DE03007-25",  # Solicita comtrades
    ]
    black_list_received_msg = ["DE07068-25", "DE07065-25"]

    machine_name = socket.gethostname()

    if machine_name == "Lenovo-Laptop" or machine_name == "SISVELOSO29PF":
        API_key = "AIzaSyDpjzJbKbAIis_4pk0QkLBZ9SssPIVxoZU"
    elif machine_name == "NB-CD-DEE" or machine_name == "SIFMEDINA98JL":
        API_key = "AIzaSyAw7Fc1_6yi65sH4Ef8Niqc3SGSydND1vs"
    else:
        API_key = "AIzaSyAw7Fc1_6yi65sH4Ef8Niqc3SGSydND1vs"

    def remove_duplicates(self):
        self.correlatives = list(set(self.correlatives))
        self.key_words = list(set(self.key_words))
