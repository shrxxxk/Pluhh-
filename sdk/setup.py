from setuptools import find_packages, setup

setup(
    name="kaggle-monitor",
    version="0.1.0",
    packages=find_packages(),
    install_requires=["requests>=2.31.0"],
    description="Mobile training monitor for Kaggle notebooks",
)
