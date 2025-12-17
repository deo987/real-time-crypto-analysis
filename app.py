import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from supabase import create_client
from data_fetcher import CoinbaseAPI


class LiveCryptoDashboard:
    def __init__(self):
        load_dotenv()
        self.api = CoinbaseAPI()
        self.supabase_url = st.secrets["SUPABASE_URL"]
        self.supabase_key = st.secrets["SUPABASE_KEY"]
        self.supabase = create_client(self.supabase_url, self.supabase_key)

    # -------------------- PRODUCTS --------------------
    def get_products_from_database(self):
        query = self.supabase.table("crypto_products").select("product_id").execute()
        if query.data:
            return [item["product_id"] for item in query.data]
        return []

    # -------------------- HISTORICAL DATA --------------------
    def fetch_historical_data(self, product_id, days):
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(days=days)

        query = (
            self.supabase.table("coinbase_data")
            .select("*")
            .eq("product_id", product_id)
            .gte("time", start_time.replace(microsecond=0).isoformat())
            .lte("time", end_time.replace(microsecond=0).isoformat())
            .order("time")
            .execute()
        )

        if not query.data:
            return pd.DataFrame()

        df = pd.DataFrame(query.data)
        df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
        return df

    # -------------------- PREDICTIONS --------------------
    def fetch_predictions(self, product_id, days):
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(days=days)

        query = (
            self.supabase.table("coinbase_predictions")
            .select("*")
            .eq("product_id", product_id)
            .gte("prediction_date", start_time.replace(microsecond=0).isoformat())
            .order("prediction_date")
            .execute()
        )

        if not query.data:
            return pd.DataFrame(columns=["prediction_date", "predicted_price"])

        df = pd.DataFrame(query.data)
        df["prediction_date"] = pd.to_datetime(
            df["prediction_date"], utc=True, errors="coerce"
        )
        return df

    # -------------------- TECHNICAL INDICATORS --------------------
    def calculate_technical_indicators(self, df):
        df["SMA20"] = df["close"].rolling(window=20).mean()
        df["EMA20"] = df["close"].ewm(span=20, adjust=False).mean()
        df["Daily_Range"] = df["high"] - df["low"]
        df["Range_SMA10"] = df["Daily_Range"].rolling(window=10).mean()
        return df

    # -------------------- LIVE TICKER --------------------
    def get_ticker_data(self, product_id):
        ticker = self.api.get_ticker(product_id)
        return {
            "price": float(ticker["price"]),
            "volume": float(ticker["volume"]),
            "bid": float(ticker["bid"]),
            "ask": float(ticker["ask"]),
            "time": pd.to_datetime(ticker["time"], utc=True),
        }

    # -------------------- CHARTS --------------------
    def create_candlestick_chart(self, df, pair):
        fig = make_subplots(
            rows=2,
            cols=1,
            shared_xaxes=True,
            row_heights=[0.7, 0.3],
            vertical_spacing=0.03,
        )

        fig.add_trace(
            go.Candlestick(
                x=df["time"],
                open=df["open"],
                high=df["high"],
                low=df["low"],
                close=df["close"],
                name="OHLC",
            ),
            row=1,
            col=1,
        )

        fig.add_trace(
            go.Bar(x=df["time"], y=df["volume"], name="Volume"),
            row=2,
            col=1,
        )

        fig.update_layout(
            title=f"{pair} Market Analysis",
            xaxis_rangeslider_visible=False,
            height=800,
        )
        return fig

    def predictions_chart(self, hist_df, pred_df, pair):
        fig = make_subplots(rows=1, cols=1)

        fig.add_trace(
            go.Scatter(
                x=hist_df["time"],
                y=hist_df["close"],
                mode="lines",
                name="Historical",
            )
        )

        if not pred_df.empty:
            fig.add_trace(
                go.Scatter(
                    x=pred_df["prediction_date"],
                    y=pred_df["predicted_price"],
                    mode="lines+markers",
                    name="Prediction",
                )
            )

        fig.update_layout(
            title=f"{pair} Price with Predictions",
            hovermode="x unified",
        )
        return fig

    # -------------------- MAIN DASHBOARD --------------------
    def run_dashboard(self):
        st.set_page_config(page_title="Crypto Dashboard", layout="wide")
        st.title("📈 Real-time Cryptocurrency Dashboard")

        products = self.get_products_from_database()

        if not products:
            st.warning("No trading pairs found in database.")
            st.stop()

        selected_pair = st.sidebar.selectbox("Select Pair", products)

        timeframe_options = {
            "Last 1 Day": 1,
            "Last 3 Days": 3,
            "Last 7 Days": 7,
            "Last 30 Days": 30,
        }

        selected_label = st.sidebar.selectbox(
            "Timeframe", list(timeframe_options.keys())
        )

        days = timeframe_options[selected_label]

        try:
            hist_df = self.fetch_historical_data(selected_pair, days)
            pred_df = self.fetch_predictions(selected_pair, days)
            ticker = self.get_ticker_data(selected_pair)

            if hist_df.empty:
                st.info("No historical data found in Supabase yet.")
                st.stop()

            hist_df = self.calculate_technical_indicators(hist_df)

            st.metric("💲 Current Price", f"${ticker['price']:.2f}")

            tab1, tab2 = st.tabs(["📈 Candlestick", "🔮 Prediction"])

            with tab1:
                st.plotly_chart(
                    self.create_candlestick_chart(hist_df, selected_pair),
                    use_container_width=True,
                )

            with tab2:
                st.plotly_chart(
                    self.predictions_chart(hist_df, pred_df, selected_pair),
                    use_container_width=True,
                )

        except Exception as e:
            st.error(f"Error loading dashboard: {e}")


if __name__ == "__main__":
    LiveCryptoDashboard().run_dashboard()
