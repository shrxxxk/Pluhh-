from setuptools import setup

setup(
    name="ml-pulse-monitor",
    version="0.1.0",
    py_modules=["monitor"],
    install_requires=["requests>=2.31.0"],
    description="Lightweight non-blocking telemetry SDK for ML Pulse (Kaggle & Colab)",
)
