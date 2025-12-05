from pathlib import Path
import socket


class Directories:
    def __init__(
        self,
        machine_name: str | None = None,
        database_name: str = "EMTP_Models_Correspondence",
    ):
        if machine_name is None:
            machine_name = socket.gethostname()

        self.server_name = machine_name
        self.database_name = database_name

        self.server_db_files_path = Path(f"C:\\{self.database_name}_Files")

        self.Msg_folder_path = self.server_db_files_path / "Msg"
        self.MsgAnnex_folder_path = self.server_db_files_path / "MsgAnnex"
        self.logs_files_path = self.server_db_files_path / "EMTP Stream Logs"

        self.ReceivedMsg_folder_path = self.Msg_folder_path / "Received"
        self.SentMsg_folder_path = self.Msg_folder_path / "Sent"

        self.server_db_files_path.mkdir(parents=True, exist_ok=True)
        self.Msg_folder_path.mkdir(parents=True, exist_ok=True)
        self.MsgAnnex_folder_path.mkdir(parents=True, exist_ok=True)
        self.logs_files_path.mkdir(parents=True, exist_ok=True)

        self.ReceivedMsg_folder_path.mkdir(parents=True, exist_ok=True)
        self.SentMsg_folder_path.mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    dirs = Directories()
    print(f"Server Name: {dirs.server_name}")
    print(f"Database Name: {dirs.database_name}")
    print(f"Server DB Files Path: {dirs.server_db_files_path}")
    print(f"Msg Folder Path: {dirs.Msg_folder_path}")
    print(f"Received Msg Folder Path: {dirs.ReceivedMsg_folder_path}")
    print(f"Sent Msg Folder Path: {dirs.SentMsg_folder_path}")
    print(f"Msg Annex Folder Path: {dirs.MsgAnnex_folder_path}")
    print(f"Logs Files Path: {dirs.logs_files_path}")
