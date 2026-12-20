"""Retry transient Windows file-sharing conflicts without altering the checkpointed trainer."""
from time import sleep
import dozen_million as trainer

def write_retry(path, value):
    for i in range(100):
        try:
            return original(path, value)
        except PermissionError:
            if i == 99:
                raise
            sleep(0.1)

if __name__ == "__main__":
    original = trainer.write
    trainer.write = write_retry
    trainer.main()
