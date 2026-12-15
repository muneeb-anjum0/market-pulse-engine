from services.worker.pipeline.enrich import install_signals, run


if __name__ == '__main__':
    install_signals()
    run()
