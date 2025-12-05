from tkinter import Tk, filedialog
from pathlib import Path
import pyodbc

import pandas as pd
import os
import shutil

"""Formato de cartas:"""
""" Correlativo | Fecha | Emmpresa | Anexos | Enlaces | Confidencial | RequiereRespuesta | Envía Modelo | Solicita Prórroga | Otra Respuesta """
"""Formato de anexo:"""
""" Correlativo | Anexo """


class DirectoryHandler2:
    def __init__(self):
        pass

    def select_file(self, file_path=None, message_title=None) -> Path | None:
        root = Tk()
        root.withdraw()
        while not file_path:
            selected_file = filedialog.askopenfilename(title=message_title)
            if selected_file != "":
                file_path = selected_file
            else:
                break
        root.destroy()
        self.file_selected = Path(file_path) if file_path else None
        return self.file_selected

    def select_folder(self, folder=None, message_title=None) -> Path | None:
        root = Tk()
        root.withdraw()
        while not folder:
            selected_folder = filedialog.askdirectory(title=message_title)
            if selected_folder != "":
                folder = selected_folder
        root.destroy()
        self.root_folder = Path(folder) if folder else None
        return self.root_folder


class AccessHandler:
    def __init__(self):
        self.cursor = None
        self.conn = None
        self.database_folder = None
        self.download_folder = None
        self.attachment_folder = None
        self.df_replies_to = None
        self.printer = Printer()

    def conect_access(self, db_file: Path):
        conn_str = (
            r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};" rf"DBQ={db_file};"
        )
        self.conn = pyodbc.connect(conn_str)
        self.cursor = self.conn.cursor()

    def get_last_id_from_table(self, table_name: str, columnID_name: str):
        self.cursor.execute(f"SELECT MAX([{columnID_name}]) FROM [{table_name}]")
        last_id = self.cursor.fetchone()[0]
        # print("Último ID:", last_id)
        return last_id

    def get_Msg_table(self, table_name: str) -> pd.DataFrame:
        query = f"SELECT * FROM [{table_name}]"
        conn = self.conn
        df_Msg_table = pd.read_sql(query, conn)
        print(list(df_Msg_table["ExternalID"]))
        return df_Msg_table

    def insert_rows_in_Msg(
        self, table_name: str, df_letter: pd.DataFrame, Registerby: str
    ):
        self.printer.print_banner("Se comienza a trabajar en tabla Msg")
        last_id = self.get_last_id_from_table("Msg", "MsgID")
        df_letter.columns = df_letter.columns.str.strip()
        columns = "(MsgTypeID, MsgDirectionID, MsgChannelID, ExternalID, MsgDate, RegisteredByID, SenderID, Comment, UnresolvedIssues, Exonerated2633, Exonerated2634)"
        # columns = "(MsgTypeID, MsgDirectionID, MsgChannelID, ExternalID, MsgDate, RegisteredByID, SenderID, Comment, UnresolvedIssues, Exonerated2633, Exonerated2634, AiAsksForExtension, AiDeliversModel, AiInconsistencies)"
        sql = f"INSERT INTO [{table_name}] {columns} VALUES (?,?,?,?,?,?,?,?,?,?,?)"

        for index, row in df_letter.iterrows():
            MsgTypeID = 1
            MsgDirectionID = 1
            MsgChannelID = 1
            ExternalID = row["Correlativo"]
            MsgDate = str(row.iloc[1]).split()[0]
            RegisteredByID = Registerby  # Fabi
            SenderID = self.get_row_id(
                table_name="Reuc",
                column_name="Razón Social",
                column_id="id",
                find_name=row["Empresa"],
            )
            Comment = "Agregado via código"
            UnresolvedIssues = False
            # Exonerated = False
            Exonerated2633 = False
            Exonerated2634 = False

            try:
                last_id += 1  # sumamos solo si vamos a insertar
                MsgID = last_id
                new_row = (
                    MsgTypeID,
                    MsgDirectionID,
                    MsgChannelID,
                    ExternalID,
                    MsgDate,
                    RegisteredByID,
                    SenderID,
                    Comment,
                    UnresolvedIssues,
                    Exonerated2633,
                    Exonerated2634,
                )

                self.cursor.execute(sql, new_row)
                new_id = int(self.cursor.execute("SELECT @@IDENTITY").fetchone()[0])
                print(f" Se agrega carta con id {new_id} en tabla Msg")

                pdf_path = self.get_correlative_pdf(correlative=ExternalID)
                copied_pdf = self.copy_pdf_to_folder(
                    correlative=ExternalID, file_path=pdf_path
                )

                self.insert_rows_in_MsgRepliesTo(
                    table_name="MsgRepliesTo",
                    correlative=ExternalID,
                    MsgID=new_id,
                    df_replies_to=self.df_replies_to,
                )
            except pyodbc.IntegrityError:
                print(f"Fila duplicada. ExternalID repetido: {ExternalID}")
                last_id = last_id - 1
                continue

        self.conn.commit()

    def insert_rows_in_MsgAnnex(self, table_name: str, df_annex: pd.DataFrame):
        self.printer.print_banner("Se comienza a trabajar en tabla MsgAnnex")
        last_id = self.get_last_id_from_table(table_name, "MsgAnnexID")
        df_annex.columns = df_annex.columns.str.strip()
        columns = "MsgID, Filename, Attached"
        sql = f"INSERT INTO [{table_name}] ({columns}) VALUES (?,?,?)"

        for index, row in df_annex.iterrows():
            MsgID = self.get_row_id(
                table_name="Msg",
                column_name="ExternalID",
                column_id="MsgID",
                find_name=row["Correlativo"],
            )
            filename = row["Anexo"]
            Attached = False
            try:
                last_id += 1
                # new_row = (last_id, MsgID, Filename, Attached)
                new_row = (MsgID, filename, Attached)
                self.cursor.execute(sql, new_row)
                new_id = int(self.cursor.execute("SELECT @@IDENTITY").fetchone()[0])
                print(
                    f"Se agrega anexo de {row['Correlativo']} en fila {new_id} en tabla MsgAnnex"
                )

                file_path = self.get_attachment_file(
                    correlative=row["Correlativo"], filename=filename
                )

                save_folder = self.database_folder / self.attachment_folder
                copied_files = self.copy_attachments_to_folder(
                    row["Correlativo"], save_folder, file_path, last_id
                )
            except pyodbc.IntegrityError:
                print(f"Fila duplicada. repetido: {filename}")
                last_id = last_id - 1
                continue
        self.conn.commit()

    def get_row_id(
        self, table_name: str, column_name: str, column_id: str, find_name: str
    ):
        """Busca que id en tabla, donde en la columna X encuentra el string buscado"""
        sql = f"SELECT [{column_id}] FROM [{table_name}] WHERE [{column_name}] = ?"
        self.cursor.execute(sql, (find_name,))
        fila = self.cursor.fetchone()
        if fila:
            # print(f"El id la columna {column_id} de '{find_name}' es:", fila[0])
            return fila[0]
        elif find_name == "":
            print(f"No se encuentró {find_name}, ya que no responde a ninguna ")
            return None

        else:
            print(f"No se encontró '{find_name}' en {table_name}")
            return None

    def get_attachment_file(self, correlative, filename):
        correlative_folder = self.download_folder / correlative
        if correlative_folder.exists():
            file_path = correlative_folder / filename
            if file_path.is_file():
                return file_path

    def get_correlative_pdf(self, correlative: str):
        correlative_path_pdf = self.download_folder / f"{correlative}.pdf"
        if correlative_path_pdf.exists():
            return correlative_path_pdf

    """
    def copy_attachments_to_folder(self, correlative, save_folder, file_path, id):
        if not file_path:
            print(f"no se encontraron archivos para {correlative}")
        destination_folder = save_folder / str(id)
        destination_folder.mkdir(parents=True, exist_ok=True)
        copied_files = []

        dest_path = destination_folder / file_path.name
        shutil.copy2(str(file_path), str(dest_path))
        copied_files.append(dest_path)
        return copied_files

    def copy_pdf_to_folder(self, correlative, file_path: Path):
        if not file_path:
            print(f"no se encontro pdf para {correlative}")
        destination_folder = database_folder / "Msg" / "Received"
        destination_folder.mkdir(parents=True, exist_ok=True)
        copied_files = []
        dest_path = destination_folder / file_path.name
        shutil.copy2(str(file_path), str(dest_path))
        copied_files.append(dest_path)
        return copied_files
    """

    def copy_attachments_to_folder(
        self, correlative: str, save_folder: Path, file_path: Path, id
    ):
        return self.copy_file_to_folder(correlative, file_path, save_folder, id)

    def copy_pdf_to_folder(self, correlative: str, file_path: Path):
        destination = self.database_folder / "Msg" / "Received"
        return self.copy_file_to_folder(correlative, file_path, destination)

    def copy_file_to_folder(
        self,
        correlative: str,
        file_path: Path,
        destination_folder: Path,
        subfolder: str | int = None,
    ) -> list[Path]:
        if not file_path:
            print(f"No se encontró archivo para {correlative}")
            return []
        final_folder = (
            destination_folder / str(subfolder) if subfolder else destination_folder
        )
        final_folder.mkdir(parents=True, exist_ok=True)
        dest_path = final_folder / file_path.name
        shutil.copy2(str(file_path), str(dest_path))
        print(f"Archivo copiado a: {dest_path}")
        return [dest_path]

    def insert_rows_in_MsgModel(self, table_name: str, new_MsgID: int):
        columns = "MsgID, ModelUnitID, ModelTypeID, Encrypted, ConsultantID"
        sql = f"INSERT INTO [{table_name}] ({columns}) VALUES (?,?,?,?,?)"
        try:
            MsgID = new_MsgID
            ModelUnitID = None
            ModelTypeID = 1  # Estandar
            Encrypted = False
            ConsultantID = None
            new_row = (MsgID, ModelUnitID, ModelTypeID, Encrypted, ConsultantID)
            self.cursor.execute(sql, new_row)
            new_id = int(self.cursor.execute("SELECT @@IDENTITY").fetchone()[0])
            print(f"---Se agrega nuevo MsgModelID {new_id} en MsgModel")

        except pyodbc.IntegrityError:
            print(f"Error al ingresar MsgID {new_MsgID}  en MsgModel")
        self.conn.commit()

    def insert_rows_in_MsgRepliesTo(
        self, table_name: str, correlative: str, MsgID: int, df_replies_to: pd.DataFrame
    ):
        # 1) Busca la fila correspondiente en df_replies_to
        row = df_replies_to.loc[
            df_replies_to["Correlativo"].astype(str).str.strip()
            == str(correlative).strip()
        ]

        if row.empty:
            print(
                f"No hay fila en df_replies_to para '{correlative}'. Omitiendo enlace."
            )
            return
        correlative_replies_to = str(row["Responde_a"].iloc[0]).strip()

        # 3) Si viene vacío/NaN -> no insertes nada
        if correlative_replies_to == "" or correlative_replies_to.lower() == "nan":
            print(f"-----La carta {correlative} no responde a otra")
            return
        # 4) Busca el MsgID de la carta a la que responde
        RepliesToID = self.get_row_id(
            table_name="Msg",
            column_name="ExternalID",
            column_id="MsgID",
            find_name=correlative_replies_to,
        )
        # 5) Si no existe en Msg -> NO insertes
        if RepliesToID is None:
            print(
                f"[WARN] No se encontró en Msg la carta referenciada '{correlative_replies_to}'. Omitiendo enlace de '{correlative}'."
            )
            return

        # 6) Insert seguro
        sql = f"INSERT INTO [{table_name}] (MsgID, RepliesToID) VALUES (?,?)"
        try:
            self.cursor.execute(sql, (int(MsgID), int(RepliesToID)))
            new_id = int(self.cursor.execute("SELECT @@IDENTITY").fetchone()[0])
            print(f"-----Se agrega nuevo MsgRepliesToID {new_id} en Tabla MsgRepliesTo")
        except pyodbc.IntegrityError:
            print(
                f"[WARN] Restricción/duplicado al enlazar {correlative} -> {correlative_replies_to}"
            )

    def set_inputs(
        self,
        df_replies_to: pd.DataFrame,
        download_folder: Path,
        database_folder: Path,
        attachment_folder: str,
    ):
        self.df_replies_to = df_replies_to
        self.download_folder = download_folder
        self.attachment_folder = attachment_folder
        self.database_folder = database_folder


class Printer:
    def __init__(self):
        pass

    def print_banner(self, message: str):
        # Margen de espacio entre el texto y los bordes
        padding = 4
        width = len(message) + padding * 2

        # Bordes decorativos
        border = "═" * width
        print(f"\n╔{border}╗")
        print(f"║{' ' * padding}{message}{' ' * padding}║")
        print(f"╚{border}╝\n")


class Printer:
    def __init__(self):
        pass

    def print_banner(self, message: str):
        # Margen de espacio entre el texto y los bordes
        padding = 4
        width = len(message) + padding * 2

        # Bordes decorativos
        border = "═" * width
        print(f"\n╔{border}╗")
        print(f"║{' ' * padding}{message}{' ' * padding}║")
        print(f"╚{border}╝\n")


if __name__ == "__main__":
    """letter and attachment file should be located in the download folder"""
    """ attachment folder should be located in the database folder"""

    letter_file = "example_letter.csv"
    attachment_file = "example_annex.csv"
    replies_to_file = "example_replies_to.csv"
    # db_access_name = "2025.08.19 2222 Modelos EMTP - copia.accdb"
    # db_access_name = "2025.09.03 1926 Modelos EMTP - copia.accdb"
    db_access_name = "2025.08.19 2222 Modelos EMTP - copia.accdb"
    attachment_folder = "MsgAnnex_ex"

    dir = DirectoryHandler2()
    database_folder = dir.select_folder(message_title="Select access database folder")
    download_folder = dir.select_folder(message_title="Select download folder")
    df_letter = pd.read_csv(dir.select_file(message_title="select letter file"))
    df_annex = pd.read_csv(dir.select_file(message_title="select attachment file"))
    df_replies_to = pd.read_csv(dir.select_file(message_title="select replies to file"))

    access = AccessHandler(
        database_folder=database_folder,
        download_folder=download_folder,
        attachment_folder=attachment_folder,
        df_replies_to=df_replies_to,
    )
    # -------------------- Actions------------------------------

    access.conect_access(db_file=database_folder / db_access_name)
    access.get_Msg_table(table_name="Msg")

    # access.insert_rows_in_Msg(table_name="Msg", df_letter=df_letter, Registerby=2)
    # access.insert_rows_in_MsgAnnex(table_name="MsgAnnex", df_annex=df_annex)

    # ---- mini pruebas
