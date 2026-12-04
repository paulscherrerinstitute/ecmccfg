supportedAxisTypes = {
    '0': 0,
    'debug': 0,
    '1': 1,
    'j': 1,
    'joint': 1,
    'physical': 1,
    'motor': 1,
    'real': 1,
    '2': 2,
    'e': 2,
    'ee': 2,
    'end_effector': 2,
    'endeffector': 2,
    'virtual': 2,
}


def normalize_boolean(value):
    """Accept binary integers as booleans, matching ECB's boolean schema."""
    if type(value) is int and value in (0, 1):
        return bool(value)
    # Leave other values to Cerberus' boolean type validation.
    return value


_scale_macro_body = r'\w+(?:=[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)?'
scale_macro = {'type': 'string',
               'regex': rf'^\$(?:\{{{_scale_macro_body}\}}|\({_scale_macro_body}\))$'}


class Schema:
    axisSchemaDict = {
        0: None,
        1: ['var',
            'axis',
            'epics',
            'encoder',
            'drive',
            'controller',
            'trajectory',
            'positionCompare',
            'touchProbe',
            'input',
            'axisPlc',
            'homing',
            'softlimits',
            'monitoring',
            'meta'],
        2: ['var',
            'axis',
            'epics',
            'encoder',
            'trajectory',
            'positionCompare',
            'touchProbe',
            'input',
            'axisPlc',
            'homing',
            'softlimits',
            'monitoring',
            'meta']
    }

    """
    schema for PLCs
    WARNING: The PLC schema _must_ be the FIRST entry of the list!!!
    """
    plcSchemaDict = {
        0: None,
        1: ['plc'],
        2: ['axisPlc', 'axis', 'encoder', 'trajectory', 'var']
    }

    encSchemaDict = {
        0: ['encoder', 'touchProbe']
    }

    def get_schema(self, keys):
        _type = type(keys)
        if _type is list:
            return {key: self.grandSchema[key] for key in keys}
        elif _type is str:
            return {keys: self.grandSchema[keys]}
        else:
            raise NotImplementedError(f'unsupported input type >>{_type}<<')

    metaSchema = {
        'type': 'dict',
        'schema': {
            'author': {'type': 'string'},
            'facility': {'type': 'string', 'default': 'SLS 2.0'},
            'device': {'type': 'string'},
            'date': {'type': 'string'},
            'md5': {'type': 'string'},
        }
    }

    plcVeloFilterSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'trajectory': {
                'type': 'dict',                    
                'schema': {
                    'enable': {'required': False, 'type': 'boolean', 'coerce': normalize_boolean},
                    'size': {'required': False, 'type': 'integer'},
                    'timeMs': {'type': 'float', 'min': 0}
                }                
            },
            'encoder': {
                'type': 'dict',                    
                'schema': {
                    'enable': {'required': False, 'type': 'boolean', 'coerce': normalize_boolean},
                    'size': {'required': False, 'type': 'integer'},
                    'timeMs': {'type': 'float', 'min': 0}
                }                
            }
        }
    }

    filterSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'velocity': {
                'type': 'dict',
                'schema': {
                    'enable': {'required': False, 'type': 'boolean', 'coerce': normalize_boolean},
                    'size': {'required': False, 'type': 'integer'},
                    'timeMs': {'type': 'float', 'min': 0}
                }
            },
            'trajectory': {
                'type': 'dict',
                'schema': {
                    'enable': {'required': False, 'type': 'boolean', 'coerce': normalize_boolean},
                    'size': {'required': False, 'type': 'integer'},
                    'timeMs': {'type': 'float', 'min': 0}
                }
            },
            'position': {
                'type': 'dict',
                'schema': {
                    'enable': {'required': False, 'type': 'boolean', 'coerce': normalize_boolean},
                    'size': {'required': False, 'type': 'integer'},
                    'timeMs': {'type': 'float', 'min': 0}
                }
            }
        }
    }

    homingSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'type': {'type': 'integer', 'allowed': [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 21, 22, 25, 26]},
            'position': {'oneof': [
                {'type': 'float'},
                {'type': 'string', 'regex': r'^\$(\{|\()\w*(=\d*(\.\d*)?)?(\}|\))$'}
            ]
            },
            'postMoveEnable': {'type': 'boolean', 'coerce': normalize_boolean},
            'postMovePosition': {'oneof': [
                {'type': 'float'},
                {'type': 'string', 'regex': r'^\$(\{|\()\w*(=\d*(\.\d*)?)?(\}|\))$'}
            ]
            },
            'latchCount': {'type': 'integer', 'min': 0},
            'velocity': {
                'type': 'dict',
                'schema': {
                    'to': {'type': 'float'},
                    'from': {'type': 'float'},
                }
            },
            'acceleration': {'type': 'float'},
            'deceleration': {'type': 'float'},
            'timeout': {'type': 'integer'},
            'refToEncIDAtStartup': {'type': 'integer', 'default': -1},
            'refAtHome': {'type': 'integer', 'default': 0},
            'tolToPrim': {'type': 'float', 'default': 0},
            'trigg': {'type': 'string'},
            'ready': {'type': 'string'},
        }
    }

    axisSchema = {
        'type': 'dict',
        'required': True,
        'schema': {
            'id': {'oneof': [
                {'type': 'integer'},
                {'type': 'string', 'regex': r'^\$(\{|\()\w*(=\d*)?(\}|\))$'}
            ]
            },
            'type': {'type': 'integer', 'default': 'joint',
                     'coerce': lambda v: supportedAxisTypes[str(v).lower().replace(" ", "")]},
            'mode': {'type': 'string', 'default': 'CSV', 'allowed': ['CSV', 'CSP', 'CSP_PC'], 'coerce': lambda v: v.upper()},
            'parameters': {'type': 'string'},
            'healthOutput': {'type': 'string'},
            'feedSwitchesOutput': {'type': 'string'},
            'feedSwitchesValue': {'type': 'integer'},
            'group': {'type': 'string'},
            'asynGroup': {'type': 'integer', 'min': -1, 'max': 2147483647},
            'tweakDist': {'type': 'float','default': 1.0},
            'autoEnable': {'type': 'dict', 'schema': {
                'enableTimeout': {'type': 'float','default': -1.0},
                'disableTimeout': {'type': 'float','default': -1.0},
                'autoDisableLatchAtTarget': {'type': 'boolean', 'coerce': normalize_boolean,'default': False},
                'atStartup': {'type': 'boolean', 'coerce': normalize_boolean,'default': False},
            }},
            'autoMode': {'type': 'dict', 'schema': {
                'modeSet': {'type': 'string'},
                'modeAct': {'type': 'string'},
                'modeCmdMotion': {'type': 'integer'},
                'modeCmdHome': {'type': 'integer'},
            }},
            'features': {'type': 'dict', 'schema': {
                'disableOnReset': {'type': 'boolean', 'coerce': normalize_boolean},
                'alarmAtHardLimits': {'type': 'boolean', 'coerce': normalize_boolean},
                'blockCom': {'type': 'boolean', 'coerce': normalize_boolean},
                'allowSrcChangeWhenEnabled': {'type': 'boolean', 'coerce': normalize_boolean},
                'allowedFunctions': {'type': 'dict', 'schema': {
                    'positioning': {'type': 'boolean', 'coerce': normalize_boolean},
                    'constantVelocity': {'type': 'boolean', 'coerce': normalize_boolean},
                    'homing': {'type': 'boolean', 'coerce': normalize_boolean}
                }}
            }}            
        }
    }

    varSchema = {
        'type': 'dict',
        'required': False
    }

    epicsSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'name': {'default': 'axis'},
            'description': {'type': 'string'},
            'precision': {'type': 'integer', 'min': 0, 'default': 3},
            'unit': {'type': 'string', 'default': 'mm'},
            'motorRecord': {
                'type': 'dict',
                'schema': {
                    'enable': {'type': 'boolean', 'coerce': normalize_boolean, 'default': True},
                    'fieldInit': {'type': 'string'},
                    'description': {'type': 'string'},
                    'pvt': {
                        'type': 'dict',
                        'schema': {
                        'npoints': {'default': 0},
                        'nreadback': {'default': 0},
                        }                    
                    },
                    'syncSoftLimits': {'type': 'boolean', 'coerce': normalize_boolean, 'default': False},
                    'restoreSoftLimits': {'type': 'boolean', 'coerce': normalize_boolean, 'default': False},
                }
            }
        }
    }

    driveSchema = {
        'type': 'dict',
        'required': True,
        'schema': {
            'numerator': {'anyof': [
                {'anyof_type': ['integer', 'float']}, scale_macro,
            ], 'default': 0},
            'denominator': {'anyof_type': ['integer', 'float'], 'default': 1, 'min': 1},
            'type': {'type': 'integer', 'default': 0, 'allowed': [0, 1]},
            'setpoint': {'required': True, 'type': 'string'},
            'control': {'required': True, 'type': 'string'},
            'status': {'type': 'string'},
            'reduceTorqueEnable': {'type': 'boolean', 'coerce': normalize_boolean, 'dependencies': ['control', 'reduceTorque']},
            'reduceTorque': {'type': 'integer', 'min': 0, 'dependencies': ['control', 'reduceTorqueEnable']},
            'enable': {'type': 'integer', 'min': 0, 'dependencies': ['control']},
            'enabled': {'type': 'integer', 'min': 0, 'dependencies': ['status']},
            'brake': {
                'type': 'dict',
                'schema': {
                    'enable': {'required': True, 'type': 'boolean', 'coerce': normalize_boolean},
                    'output': {'required': True, 'type': 'string'},
                    'openDelay': {'type': 'integer', 'min': 0},
                    'openDelayMs': {'type': 'float', 'min': 0},
                    'closeAhead': {'type': 'integer', 'min': 0},
                    'closeAheadMs': {'type': 'float', 'min': 0}
                }
            },
            'warning': {'type': 'integer', 'min': 0, 'dependencies': ['status']},
            'reset': {'type': 'integer', 'min': 0, 'dependencies': ['control']},
            'error': {'type': 'list', 'maxlength': 3, 'schema': {'anyof_type': ['integer', 'string']}, 'dependencies': ['status']},
            'lookuptable': {
                'type': 'dict',
                'schema': {
                    'filename': {'required': True, 'type': 'string'},
                    'range': {'type': 'float', 'min': 0},
                    'scale': {'type': 'float'},
                    'enable': {'type': 'boolean', 'coerce': normalize_boolean},
                }
            },
        }
    }

    touchProbeSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'position': {'required': True, 'type': 'string'},
            'timestamp': {'type': 'string'},
            'control': {'required': True, 'type': 'string'},
            'controlBit': {'type': 'integer', 'default': 0},
            'status': {'required': True, 'type': 'string'},
            'statusBit': {'type': 'integer', 'default': 0},
            'armCmd': {'type': 'integer', 'default': 17},
            'armBits': {'type': 'integer', 'default': 5},
        }
    }

    encoderPowerSchema = {
        'type': 'dict',
        'schema': {
            'enable': {'type': 'boolean', 'coerce': normalize_boolean, 'default': False},
            'output': {'type': 'string'},
            'activeHigh': {'type': 'boolean', 'coerce': normalize_boolean, 'default': True},
            'startupDelay': {'type': 'float', 'min': 0, 'default': 0.1},
            'startupTimeout': {'type': 'float', 'min': 0, 'default': 5.0},
            'idleDelay': {'type': 'float', 'min': 0, 'default': 2.0},
            'backup': {
                'type': 'dict',
                'schema': {
                    'encoder': {'required': True, 'type': 'integer', 'min': 1, 'max': 8},
                    'maxPositionDifference': {'required': True, 'type': 'float', 'min': 0},
                }
            },
        }
    }

    encoderSchema = {
        'type': 'dict',
        'required': True,
        'schema': {
            'source': {'type': 'integer', 'allowed': [0, 1], 'default': 0},
            'numerator': {'oneof': [
                {'anyof_type': ['integer', 'float']},
                {'type': 'string', 'regex': r'^\$(\{|\()\w*(=\d*(\.\d*)?)?(\}|\))$'}
                ], 'default': 0.0
            },
            'denominator': {'anyof': [
                {'anyof_type': ['integer', 'float'], 'min': 1}, scale_macro,
            ], 'default': 1},
            'type': {'type': 'integer', 'allowed': [0, 1], 'default': 0},
            'mask': {'type': 'string'},
            'bits': {'type': 'integer', 'min': 0, 'max': 64, 'default': 16},
            'absBits': {'type': 'integer', 'min': 0, 'max': 64, 'default': 25},
            'absOffset': {'oneof': [
                {'type': 'float'},
                {'type': 'string', 'regex': r'^\$(\{|\()\w*(=\d*(\.\d*)?)?(\}|\))$'}
                ], 'default': 0.0
            },
            'lookuptable': {
                'type': 'dict',
                'schema': {
                    'filename': {'required': True, 'type': 'string'},
                    'range': {'type': 'float'},
                    'scale': {'type': 'float'},
                    'enable': {'type': 'boolean', 'coerce': normalize_boolean},
                }
            },
            'unit': {'type': 'string'},
            'delayComp': {
                'type': 'dict',
                'schema': {
                    'time': {'type': 'float'},
                    'timeMs': {'type': 'float'},
                    'enable': {'type': 'boolean', 'coerce': normalize_boolean},
                }
            },
            'allowOverUnderFlow': {'type': 'boolean', 'coerce': normalize_boolean},
            'desc': {'type': 'string'},
            'position': {'type': 'string'},
            'control': {'type': 'string'},
            'status': {'type': 'string'},
            'warning': {'type': 'integer', 'min': 0, 'dependencies': ['status']},
            'ready': {'type': 'integer', 'min': 0, 'dependencies': ['status']},
            'reset': {'type': 'integer', 'min': 0, 'dependencies': ['control']},
            'error': {'type': 'list', 'maxlength': 3, 'schema': {'anyof_type': ['integer', 'string']}, 'dependencies': ['status']},
            'filter': filterSchema,
            'latch': {
                'type': 'dict',
                'schema': {
                    'position': {'required': True, 'type': 'string'},
                    'timestamp': {'type': 'string'},
                    'control': {'type': 'integer', 'default': 0},
                    'armCmd': {'type': 'integer', 'default': 1},
                    'armBits': {'type': 'integer', 'default': 1},
                    'status': {'type': 'integer', 'default': 0},
                }
            },
            'touchProbe': touchProbeSchema,
            'power': encoderPowerSchema,
            'primary': {'type': ['boolean', 'integer' ]},
            'homing': homingSchema,
            'useAsCSPDrvEnc': {'type': ['boolean', 'integer' ]},
        }
    }

    controllerSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'Kp': {'type': 'float', 'default': 1., 'min': 0},
            'Ki': {'type': 'float', 'min': 0},
            'TiMs': {'type': 'float', 'min': 0},
            'Kd': {'type': 'float', 'min': 0},
            'TdMs': {'type': 'float', 'min': 0},
            'Kff': {'type': 'float', 'default': 1., 'min': 0},
            'resetIAtRmp': {'type': 'boolean', 'coerce': normalize_boolean, 'required': False},
            'freezeIAtRmp': {'type': 'boolean', 'coerce': normalize_boolean, 'required': False},
            'inner': {
                'type': 'dict',
                'required': False,
                'schema': {
                    'Kp': {'type': 'float', 'default': 1., 'min': 0},
                    'Ki': {'type': 'float', 'min': 0},
                    'TiMs': {'type': 'float', 'min': 0},
                    'Kd': {'type': 'float', 'min': 0},
                    'TdMs': {'type': 'float', 'min': 0},
                    'tol': {'type': 'float', 'default': 0., 'min': 0},
                }
            },
            'limits': {
                'type': 'dict',
                'required': False,
                'schema': {
                    'minOutput': {'type': 'float'},
                    'maxOutput': {'type': 'float'},
                    'minIntegral': {'type': 'float'},
                    'maxIntegral': {'type': 'float'},
                }
            },
            'deadband': {
                'type': 'dict',
                'required': False,
                'schema': {
                    'tol': {'type': 'float', 'min': 0},
                    'time': {'type': 'integer', 'min': 0},
                    'timeMs': {'type': 'float', 'min': 0},
                }
            },
        }
    }

    positionCompareSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'output': {'required': True, 'type': 'string'},
            'activate': {'required': True, 'type': 'string'},
            'startTime': {'required': True, 'type': 'string'},
            'minLeadMs': {'type': 'float', 'min': 0, 'default': 2.0},
            'maxLeadMs': {'type': 'float', 'min': 0, 'default': 100.0},
            'activateIdle': {'type': 'integer', 'min': 0, 'default': 3},
            'activateSchedule': {'type': 'integer', 'min': 0, 'default': 0},
            'pulseWidthMs': {'type': 'float', 'min': 0, 'default': 0.0},
            'resetValue': {'type': 'integer', 'min': 0, 'default': 0},
        }
    }

    trajectorySchema = {
        'type': 'dict',
        'required': True,
        'schema': {
            'source': {'type': 'integer', 'default': 0, 'allowed': [0, 1]},
            'type': {'type': 'integer', 'default': 0, 'allowed': [0, 1]},
            'axis': {
                'required': True,
                'type': 'dict',
                'schema': {
                    'velocity': {'required': True, 'type': 'float'},
                    'acceleration': {'required': True, 'type': 'float'},
                    'jerk': {'type': 'float'},
                    'deceleration': {'type': 'float'},
                    'emergencyDeceleration': {'type': 'float'}
                }
            },
            'jog': {
                'type': 'dict',
                'schema': {
                    'velocity': {'type': 'float'},
                    'acceleration': {'type': 'float'},
                }
            },
            'modulo': {
                'type': 'dict',
                'schema': {
                    'range': {'type': 'float', 'default': 0.},
                    'type': {'type': 'integer', 'default': 0, 'allowed': [0, 1, 2, 3]}
                }
            },
        }
    }

    inputSchema = {
        'type': 'dict',
        'required': True,
        'schema': {
            'limit': {
                'type': 'dict',
                'required': True,
                'schema': {
                    'forward': {'required': True, 'type': 'string'},
                    'forwardPolarity': {'type': 'integer', 'allowed': [0, 1]},
                    'backward': {'required': True, 'type': 'string'},
                    'backwardPolarity': {'type': 'integer', 'allowed': [0, 1]},
                    'latchInput': {'type': 'boolean', 'coerce': normalize_boolean}
                }
            },
            'home': {'required': False, 'type': 'string'},
            'homePolarity': {'type': 'integer', 'allowed': [0, 1]},
            'interlock': {'required': False, 'type': 'string'},
            'interlockPolarity': {'type': 'integer', 'allowed': [0, 1]},
            'analog': {
                'type': 'dict',
                'required': False,
                'schema': {
                    'interlock': {'required': False, 'type': 'string'},
                    'rawLimit': {'required': False, 'type': 'float'},
                    'interlockPolarity': {'required': False, 'type': 'integer', 'allowed': [0, 1]},
                    'enable': {'required': False, 'type': 'boolean', 'coerce': normalize_boolean},
                }
            },
        }
    }

    axisPlcSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'enable': {'required': True, 'type': 'boolean', 'coerce': normalize_boolean},
            'externalCommands': {'type': 'boolean', 'coerce': normalize_boolean},
            'filter': filterSchema,
            'velocity_filter': plcVeloFilterSchema,
            'file': {'type': 'string'},
            'macros': {'type': 'string'},
            'code': {'type': 'list', 'schema': {'type': 'string'}},
        }
    }

    plcSchema = {
        'type': 'dict',
        'required': True,
        'schema': {
            'id': {'required': True, 'type': 'integer'},
            'enable': {'type': 'boolean', 'coerce': normalize_boolean},
            'rateMilliseconds': {'type': 'integer'},
            'file': {'type': 'string'},
            'macros': {'type': 'string'},
            'code': {'type': 'list', 'schema': {'type': 'string'}},
        }
    }

    softlimitsSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'enable': {'required': False, 'type': 'boolean', 'coerce': normalize_boolean},
            'forwardEnable': {'type': 'boolean', 'coerce': normalize_boolean, 'dependencies': ['forward', 'enable']},
            'forward': {'type': 'float', 'dependencies': ['forwardEnable']},
            'backwardEnable': {'type': 'boolean', 'coerce': normalize_boolean, 'dependencies': ['backward', 'enable']},
            'backward': {'type': 'float', 'dependencies': ['backwardEnable']},
        }
    }

    monitoringSchema = {
        'type': 'dict',
        'required': False,
        'schema': {
            'lag': {
                'type': 'dict',
                'required': False,
                'default': {'enable': False, 'tolerance': 0.0},
                'schema': {
                    'enable': {'required': True, 'type': 'boolean', 'coerce': normalize_boolean, 'dependencies': ['tolerance']},
                    'tolerance': {'type': 'float', 'min': 0.0},
                    'time': {'type': 'integer', 'min': 0},
                    'timeMs': {'type': 'float', 'min': 0},
                }
            },
            'target': {
                'type': 'dict',
                'required': False,
                'schema': {
                    'enable': {'required': True, 'type': 'boolean', 'coerce': normalize_boolean, 'dependencies': ['tolerance']},
                    'tolerance': {'type': 'float', 'min': 0.0},
                    'time': {'type': 'integer', 'min': 0},
                    'timeMs': {'type': 'float', 'min': 0},
                    'slaveControlDeadband': {
                        'type': 'dict',
                        'required': False,
                        'schema': {
                            'tolerance': {'required': True, 'type': 'float', 'min': 0.0},
                            'time': {'type': 'integer', 'min': 0},
                            'timeMs': {'type': 'float', 'min': 0},
                        }
                    },
                }
            },
            'velocity': {
                'type': 'dict',
                'required': False,
                'schema': {
                    'enable': {'required': True, 'type': 'boolean', 'coerce': normalize_boolean, 'dependencies': ['max']},
                    'max': {'type': 'float', 'min': 0.0},
                    'time': {
                        'type': 'dict',
                        'schema': {
                            'trajectory': {'type': 'integer', 'min': 0},
                            'drive': {'type': 'integer', 'min': 0},
                        }
                    },
                    'timeMs': {
                        'type': 'dict',
                        'schema': {
                            'trajectory': {'type': 'float', 'min': 0},
                            'drive': {'type': 'float', 'min': 0},
                        }
                    },
                }
            },
            'velocityDifference': {
                'type': 'dict',
                'required': False,
                'schema': {
                    'enable': {'required': True, 'type': 'boolean', 'coerce': normalize_boolean, 'dependencies': ['max']},
                    'max': {'type': 'float', 'min': 0.0},
                    'time': {
                        'type': 'dict',
                        'schema': {
                            'trajectory': {'type': 'integer', 'min': 0},
                            'drive': {'type': 'integer', 'min': 0},
                        }
                    },
                    'timeMs': {
                        'type': 'dict',
                        'schema': {
                            'trajectory': {'type': 'float', 'min': 0},
                            'drive': {'type': 'float', 'min': 0},
                        }
                    },
                }
            },
            'stall': {
                'type': 'dict',
                'required': False,
                'schema': {
                    'enable': {'type': 'boolean', 'coerce': normalize_boolean},
                    'time': {
                        'type': 'dict',
                        'schema': {
                            'timeout': {'type': 'integer', 'min': 0},
                            'timeoutMs': {'type': 'float', 'min': 0},
                            'factor': {'type': 'float', 'min': 0},
                        }
                    },
                }
            },
        }
    }

    grandSchema = {
        'var': varSchema,
        'axis': axisSchema,
        'epics': epicsSchema,
        'encoder': encoderSchema,
        'drive': driveSchema,
        'controller': controllerSchema,
        'trajectory': trajectorySchema,
        'touchProbe': touchProbeSchema,
        'positionCompare': positionCompareSchema,
        'input': inputSchema,
        'axisPlc': axisPlcSchema,
        'plc': plcSchema,
        'homing': homingSchema,
        'softlimits': softlimitsSchema,
        'monitoring': monitoringSchema,
        'meta': metaSchema
    }
