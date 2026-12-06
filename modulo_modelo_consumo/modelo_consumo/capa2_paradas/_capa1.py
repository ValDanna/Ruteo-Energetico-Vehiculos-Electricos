"""Hace visibles los archivos de la capa 1 (modelo.py, parametros.py, franjas_horarias.py, vehiculos_flota.py, interfaz_grafo.py...).
Por defecto los busca en la carpeta de arriba; si estan en otro lado: export CAPA1_DIR=/ruta/a/capa1"""
import os, sys
CAPA1_DIR = os.environ.get("CAPA1_DIR", os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
if CAPA1_DIR not in sys.path: sys.path.insert(0, CAPA1_DIR)
