
import codecs
import io
import sys
import argparse
import logging
import time
import os

from lib.blockchain import Abe, BlockchainInfo, Insight, BlockExplorerCom
from lib.wallet import Wallet


def main():

    # Argomenti dello script
    parser = argparse.ArgumentParser(
        description="A script to perform dictionary wallet checks."
    )

    parser.add_argument(
        "-t",
        action="store",
        dest="type",
        help="Blockchain lookup type ({}|{}|{}|{})".format(
            Abe.STRING_TYPE,
            BlockchainInfo.STRING_TYPE,
            Insight.STRING_TYPE,
            BlockExplorerCom.STRING_TYPE
        ),
        required=True
    )

    parser.add_argument(
        "-d",
        action="store",
        dest="dict_file",
        help="Dictionary file (e.g. dictionary.txt)",
        required=True
    )

    parser.add_argument(
        "-o",
        action="store",
        dest="output_file",
        help="Legacy output file option",
        required=False
    )

    parser.add_argument(
        "-s",
        action="store",
        dest="server",
        help="Abe server address (e.g. localhost)"
    )

    parser.add_argument(
        "-p",
        action="store",
        dest="port",
        help="Abe port (e.g. 2751)"
    )

    parser.add_argument(
        "-c",
        action="store",
        dest="chain",
        help="Abe chain string (e.g. Bitcoin)"
    )

    parser.add_argument(
        "-k",
        action="store_true",
        dest="is_private_key",
        default=False,
        help="Treat each word as a hex or WIF private key"
    )

    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 1.2"
    )

    args = parser.parse_args()

    # Configurazione console
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s"
    )

    # Controllo del tipo di connessione
    valid_types = (
        BlockchainInfo.STRING_TYPE,
        Abe.STRING_TYPE,
        Insight.STRING_TYPE,
        BlockExplorerCom.STRING_TYPE
    )

    if args.type not in valid_types:
        logging.error("Invalid -t option specified.")
        sys.exit(1)

    # Controllo delle opzioni necessarie per Abe
    if args.type == Abe.STRING_TYPE:

        if not args.server:
            logging.error("Abe server (-s) must be specified.")
            sys.exit(1)

        if not args.port:
            logging.error("Abe port (-p) must be specified.")
            sys.exit(1)

        if not args.chain:
            logging.error("Abe chain (-c) must be specified.")
            sys.exit(1)

    # Scelta della connessione
    if args.type == Abe.STRING_TYPE:

        blockexplorer = Abe(
            args.server,
            args.port,
            args.chain
        )

    elif args.type == BlockchainInfo.STRING_TYPE:

        blockexplorer = BlockchainInfo()

    elif args.type == Insight.STRING_TYPE:

        blockexplorer = Insight()

    elif args.type == BlockExplorerCom.STRING_TYPE:

        blockexplorer = BlockExplorerCom()

    else:
        logging.error(
            "Invalid lookup type specified '{}'".format(args.type)
        )
        sys.exit(1)

    # Percorso della cartella dello script
    script_dir = os.path.dirname(
        os.path.abspath(__file__)
    )

    # Cartella Risultati
    results_dir = os.path.join(
        script_dir,
        "Risultati"
    )

    # Crea la cartella se non esiste
    os.makedirs(
        results_dir,
        exist_ok=True
    )

    # Percorsi dei file dei risultati
    test_path = os.path.join(
        results_dir,
        "Test.txt"
    )

    balance_path = os.path.join(
        results_dir,
        "Balance.txt"
    )

    # Apertura dei file in modalità append
    # I risultati precedenti non vengono cancellati
    try:

        f_test = codecs.open(
            test_path,
            "a",
            encoding="utf-8"
        )

        f_balance = codecs.open(
            balance_path,
            "a",
            encoding="utf-8"
        )

    except Exception as e:

        logging.error(
            "Failed to open result files: {}".format(e)
        )
        sys.exit(1)

    logging.info(
        "Risultati con saldo zero: {}".format(test_path)
    )

    logging.info(
        "Risultati con saldo positivo: {}".format(balance_path)
    )

    # Il dizionario viene aperto in binario per poter svuotare le righe
    # già elaborate senza riscrivere tutto il file a ogni tentativo.
    dictionary_path = os.path.abspath(args.dict_file)
    processed_path = os.path.join(results_dir, "Elaborate.txt")

    logging.info("Opening dictionary file {}".format(args.dict_file))
    try:
        f_dictionary = open(dictionary_path, "r+b")
    except Exception as e:
        logging.error(
            "Failed to open dictionary file {}. Error: {}".format(
                args.dict_file, e
            )
        )
        f_test.close()
        f_balance.close()
        sys.exit(1)

    logging.info("Opening session for {}".format(args.type))
    try:
        blockexplorer.open_session()
    except Exception as e:
        logging.error("Failed to open session: {}".format(e))
        f_dictionary.close()
        f_test.close()
        f_balance.close()
        sys.exit(1)

    def mark_processed(word, line_start, line_end, content_length, f_processed):
        # Registro prima la parola, poi la cancello dalla riga del dizionario.
        # Se il programma si interrompe tra le due operazioni, al massimo
        # la parola può comparire due volte in Elaborate.txt; non viene persa.
        f_processed.write(word + "\n")
        f_processed.flush()

        f_dictionary.seek(line_start)
        f_dictionary.write(b" " * content_length)
        f_dictionary.flush()
        f_dictionary.seek(line_end)

    def compact_dictionary(path):
        # Alla fine elimina le righe svuotate, lasciando solo quelle da provare.
        temp_path = path + ".tmp"
        with open(path, "rb") as source, open(temp_path, "wb") as target:
            for raw_line in source:
                content = raw_line.rstrip(b"\r\n")
                if content.strip(b" \t"):
                    target.write(raw_line)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp_path, path)

    try:
        with codecs.open(processed_path, "a", encoding="utf-8") as f_processed:
            processed_count = 0

            while True:
                line_start = f_dictionary.tell()
                raw_line = f_dictionary.readline()
                if not raw_line:
                    break

                line_end = f_dictionary.tell()
                content = raw_line.rstrip(b"\r\n")

                # Le righe vuote o già svuotate sono saltate.
                if not content.strip(b" \t"):
                    continue

                try:
                    dictionary_word = content.decode("utf-8")
                except UnicodeDecodeError:
                    dictionary_word = "<non-utf8:{}>".format(content.hex())
                    logging.warning("Riga non UTF-8: la segno come elaborata.")
                    mark_processed(
                        dictionary_word, line_start, line_end,
                        len(content), f_processed
                    )
                    processed_count += 1
                    continue

                # Creazione del wallet
                try:
                    wallet = Wallet(
                        dictionary_word,
                        args.is_private_key
                    )
                except Exception:
                    # Anche una parola non valida è stata provata.
                    mark_processed(
                        dictionary_word, line_start, line_end,
                        len(content), f_processed
                    )
                    processed_count += 1
                    continue

                # Recupero dei bitcoin ricevuti
                retry = 0
                retry_count = 6
                sleep_seconds = 10
                received_ok = False

                while retry < retry_count:
                    try:
                        received_bitcoins = blockexplorer.get_received(
                            wallet.address
                        )
                        received_ok = True
                        break
                    except Exception as e:
                        retry += 1
                        if retry < retry_count:
                            logging.warning(
                                "Failed to get proper response for received "
                                "bitcoins. Retry in {} seconds.".format(
                                    sleep_seconds
                                )
                            )
                            time.sleep(sleep_seconds)
                        else:
                            logging.error(
                                "Failed to get response for received bitcoins "
                                "after {} attempts. Word kept in dictionary: {}. "
                                "Error: {}".format(
                                    retry_count, dictionary_word, e
                                )
                            )

                if not received_ok:
                    # Non è un tentativo completato: la parola resta nel file.
                    f_dictionary.seek(line_end)
                    continue

                # Se non ha mai ricevuto bitcoin, il controllo è completato.
                if received_bitcoins == 0:
                    mark_processed(
                        dictionary_word, line_start, line_end,
                        len(content), f_processed
                    )
                    processed_count += 1
                    if processed_count % 100 == 0:
                        logging.info("Parole elaborate: {}".format(processed_count))
                    continue

                # Recupero del saldo attuale
                retry = 0
                retry_count = 5
                sleep_seconds = 15
                balance_ok = False

                while retry < retry_count:
                    try:
                        current_balance = blockexplorer.get_balance(
                            wallet.address
                        )
                        balance_ok = True
                        break
                    except Exception as e:
                        retry += 1
                        if retry < retry_count:
                            logging.warning(
                                "Failed to get proper response for balance. "
                                "Retry in {} seconds.".format(sleep_seconds)
                            )
                            time.sleep(sleep_seconds)
                        else:
                            logging.error(
                                "Failed to get response for balance after "
                                "{} attempts. Word kept in dictionary: {}. "
                                "Error: {}".format(
                                    retry_count, dictionary_word, e
                                )
                            )

                if not balance_ok:
                    # Non cancellare: il saldo non è stato verificato.
                    f_dictionary.seek(line_end)
                    continue

                if current_balance == 0:
                    f_test.write(dictionary_word + "\n")
                    f_test.flush()
                    logging.info(dictionary_word)

                elif current_balance > 0:
                    output = (
                        "Info:{},{:.8f},{},{},{:.8f}".format(
                            dictionary_word,
                            received_bitcoins,
                            wallet.address,
                            wallet.private_key,
                            current_balance
                        )
                    )
                    f_balance.write(output + "\n")
                    f_balance.flush()
                    logging.info(output)

                mark_processed(
                    dictionary_word, line_start, line_end,
                    len(content), f_processed
                )
                processed_count += 1
                if processed_count % 100 == 0:
                    logging.info("Parole elaborate: {}".format(processed_count))

    finally:
        f_dictionary.close()
        f_test.close()
        f_balance.close()
        blockexplorer.close_session()

        # Compatta il file una volta sola: durante l'esecuzione le righe
        # completate vengono svuotate subito, senza riscrivere tutto l'elenco.
        try:
            compact_dictionary(dictionary_path)
        except Exception as e:
            logging.error("Non sono riuscito a compattare il dizionario: %s", e)

        logging.info("Ricerca terminata.")
        logging.info("Parole completate: %s", processed_path)
        logging.info("Parole ancora da provare: %s", dictionary_path)
        logging.info("Risultati salvati nella cartella Risultati.")


if __name__ == "__main__":
    main()
