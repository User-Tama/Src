from abc import ABC
import logging
import time
import requests


class BaseBlockExplorer(ABC):
    def __init__(self, timeout=30):
        self.session = None
        self.timeout = timeout
        self._base_url = None
        self._base_url_received = None
        self._base_url_balance = None
        self._received_suffix = ""
        self._balance_suffix = ""

    def open_session(self):
        logging.info("Opening new session to %s", self._base_url)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
        })

    def close_session(self):
        logging.debug("Closing session")
        if self.session:
            self.session.close()
            self.session = None

    def _fetch_value(self, url, label):
        if not self.session:
            raise RuntimeError(f"Error: Need to open_session first before executing {label}")
        logging.debug("requesting data from %s", url)
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        text = response.text.strip()
        try:
            return self.text_to_float(text)
        except Exception:
            logging.error("Got invalid response for %s: '%s'", label, text[:200])
            raise

    def get_received(self, public_address):
        received_url = f"{self._base_url_received}/{public_address}{self._received_suffix}"
        return self._fetch_value(received_url, "get_received")

    def get_balance(self, public_address):
        balance_url = f"{self._base_url_balance}/{public_address}{self._balance_suffix}"
        return self._fetch_value(balance_url, "get_balance")

    def get_address_info(self, public_address):
        """Restituisce (totale_ricevuto_BTC, saldo_corrente_BTC)."""
        return (
            self.get_received(public_address),
            self.get_balance(public_address),
        )

    @staticmethod
    def text_to_float(text):
        return float(text.strip())

    @staticmethod
    def satoshi_to_btc(value):
        return float(value) / 100_000_000.0


class Abe(BaseBlockExplorer):
    STRING_TYPE = "abe"

    def __init__(self, server, port, chain, timeout=30):
        super().__init__(timeout=timeout)
        self.server = server
        self.port = port
        self.chain = chain
        self._base_url = f"http://{self.server}:{self.port}"
        self._base_url_received = f"{self._base_url}/chain/{self.chain}/q/getreceivedbyaddress"
        self._base_url_balance = f"{self._base_url}/chain/{self.chain}/q/addressbalance"


class BlockchainInfo(BaseBlockExplorer):
    STRING_TYPE = "blockchaininfo"

    def __init__(self, api_limit_seconds=10, timeout=30):
        super().__init__(timeout=timeout)
        self._api_limit_seconds = api_limit_seconds
        logging.info(
            "Pausa API Blockchain.info: %s secondi tra le richieste",
            self._api_limit_seconds,
        )
        self._base_url = "https://blockchain.info"
        self._base_url_received = f"{self._base_url}/q/getreceivedbyaddress"
        self._base_url_balance = f"{self._base_url}/q/addressbalance"

    def get_address_info(self, public_address):
        """Usa /balance (molto più leggero di /rawaddr) con fallback su Blockstream."""
        if not self.session:
            raise RuntimeError("Devi chiamare open_session() prima della richiesta")

        time.sleep(self._api_limit_seconds)

        # 1. Tentativo con endpoint leggero /balance di blockchain.info
        url = f"{self._base_url}/balance?active={public_address}"
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            addr_data = data.get(public_address)
            if addr_data and "total_received" in addr_data and "final_balance" in addr_data:
                return (
                    self.satoshi_to_btc(addr_data["total_received"]),
                    self.satoshi_to_btc(addr_data["final_balance"]),
                )
        except Exception as e:
            logging.warning("Blockchain.info fallito (%s), uso fallback Blockstream...", e)

        # 2. Fallback automatico su Blockstream API se blockchain.info blocca o limita
        fallback_url = f"https://blockstream.info{public_address}"
        response = self.session.get(fallback_url, timeout=self.timeout)
        response.raise_for_status()
        stats = response.json().get("chain_stats", {})
        funded = stats.get("funded_txo_sum", 0)
        spent = stats.get("spent_txo_sum", 0)
        return (
            self.satoshi_to_btc(funded),
            self.satoshi_to_btc(funded - spent),
        )

    def get_balance(self, public_address):
        _, balance = self.get_address_info(public_address)
        return balance

    def get_received(self, public_address):
        received, _ = self.get_address_info(public_address)
        return received


class _EsploraExplorer(BaseBlockExplorer):
    """Classe interna per API Esplora (Blockstream / Mempool) al posto dei vecchi Insight/BlockExplorer."""

    def __init__(self, base_url="https://blockstream.info", timeout=30):
        super().__init__(timeout=timeout)
        self._base_url = base_url.rstrip("/")

    def get_address_info(self, public_address):
        if not self.session:
            raise RuntimeError("Devi chiamare open_session() prima della richiesta")

        url = f"{self._base_url}/address/{public_address}"
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()

        stats = data.get("chain_stats", {})
        funded = stats.get("funded_txo_sum", 0)
        spent = stats.get("spent_txo_sum", 0)

        return (
            self.satoshi_to_btc(funded),
            self.satoshi_to_btc(funded - spent),
        )

    def get_balance(self, public_address):
        _, balance = self.get_address_info(public_address)
        return balance

    def get_received(self, public_address):
        received, _ = self.get_address_info(public_address)
        return received


class BlockExplorerCom(_EsploraExplorer):
    STRING_TYPE = "blockexplorercom"

    def __init__(self, timeout=30):
        super().__init__(base_url="https://blockstream.info", timeout=timeout)


class Insight(_EsploraExplorer):
    STRING_TYPE = "insight"

    def __init__(self, base_url="https://mempool.space", timeout=30):
        super().__init__(base_url=base_url, timeout=timeout)
