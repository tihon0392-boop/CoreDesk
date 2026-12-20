import sys
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication
from database.storage import Storage
from ui.main_window import CoreDeskMainWindow

SERVER_NAME = "CoreDesk_SingleInstance_IPC"


def send_to_running_instance(payload: str) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if socket.waitForConnected(250):
        socket.write(payload.encode("utf-8"))
        socket.flush()
        socket.waitForBytesWritten(500)
        socket.disconnectFromServer()
        return True
    return False


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("CoreDesk")
    app.setQuitOnLastWindowClosed(False)

    initial_path = next(iter(sys.argv[1:]), None)
    if send_to_running_instance(initial_path or "__SHOW__"):
        sys.exit(0)

    QLocalServer.removeServer(SERVER_NAME)
    ipc_server = QLocalServer()
    ipc_server.listen(SERVER_NAME)

    storage = Storage()
    window = CoreDeskMainWindow(storage, initial_path=initial_path)

    def on_new_connection():
        conn = ipc_server.nextPendingConnection()
        if conn and conn.waitForReadyRead(300):
            msg = bytes(conn.readAll()).decode("utf-8", errors="ignore").strip()
            window.handle_external_open(msg)
            conn.disconnectFromServer()

    ipc_server.newConnection.connect(on_new_connection)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
