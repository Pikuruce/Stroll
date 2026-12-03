from lib.src.pages.play import Play
from lib.src.components.select_screen import SelectScreen


class Stroll(Play):
    def __init__(self) -> None:
        super().__init__()

        self.select_screen = SelectScreen(self)
        self.select_screen.addItem("Start", self.beginGame)
        self.select_screen.addItem(
            f"Bulk loading of terrain: {'ON' if self.bulk_load else 'OFF'}",
            self.toggleBulkLoad,
        )
        self.select_screen.addItem(
            f"Displaying hitboxes: {'ON' if self.debug else 'OFF'}",
            self.toggleDebug,
        )
        self.select_screen.openScreen()
        self.playTitle()

    def beginGame(self) -> None:
        self.select_screen.closeScreen()
        self.stopTitle()
        self.title = False
        self.startGame()

    def toggleBulkLoad(self) -> None:
        enabled = self.changeBulkLoad()
        self.select_screen.setText(
            1, f"Bulk loading of terrain: {'ON' if enabled else 'OFF'}"
        )

    def toggleDebug(self) -> None:
        enabled = self.changeDebug()
        self.select_screen.setText(
            2, f"Displaying hitboxes: {'ON' if enabled else 'OFF'}"
        )
