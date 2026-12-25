"""Build the labeled 10k pair from the checkpoints used in the timed matches."""
import build

if __name__ == "__main__":
    build.WEIGHTS = {
        "JEPAguppy": "32446771109ff42147017a24e1943b05dce6c7305502c31e55bc6b7e1d913d4b",
        "NNUEguppy": "126492abf007a157bee2727a35db8f98c8bc830f4864cb80442648578fc080d5",
    }
    build.build()
