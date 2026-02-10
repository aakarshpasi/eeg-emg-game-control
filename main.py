import sys
from brainflow.board_shim import BoardIds
from src.bci_manager import BCIManager
from src.game_engine import GameEngine


def main():
    print("Initializing BCI Manager...")
    bci = BCIManager(board_id=BoardIds.CYTON_BOARD.value, serial_port="/dev/cu.usbserial-DP05IPBZ")
    #bci = BCIManager()
    bci.start_stream()

    try:
        # start game, inject BCI instance into game engine
        print("Starting Game Engine...")
        game = GameEngine(bci_controller=bci)
        game.run()

    except KeyboardInterrupt:
        print("\nQuitting...")

    finally:
        # cleanup
        print("Stopping BCI Stream...")
        bci.stop_stream()
        sys.exit()


if __name__ == "__main__":
    main()
