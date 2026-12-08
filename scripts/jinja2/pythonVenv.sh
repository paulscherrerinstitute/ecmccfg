#!/bin/bash
set -e

while getopts d: arg
do
    case "${arg}" in
        d) TMP_DIR=${OPTARG};;
    esac
done

ENV_DIR="${TMP_DIR=/tmp}"/.venv
if [ -r /tmp/.venv/bin/activate ] && [ -x /tmp/.venv/bin/python ]; then
    ENV_DIR=/tmp/.venv
fi

if [ -r "${ENV_DIR}/bin/activate" ] && [ -x "${ENV_DIR}/bin/python" ]; then
    . "${ENV_DIR}"/bin/activate
else
    python3 -m venv "${ENV_DIR}"
    . "${ENV_DIR}"/bin/activate
    pip3 install wheel pyyaml jinja2-cli yamllint Cerberus
fi
