"""PythonFMU 슬레이브 — 로터-베어링 진동 물리모델 (FMI 2.0 Co-Simulation).

OpenModelica 5-DoF 모델의 경량 대체. 단일 질량 Jeffcott 로터를 베어링 강성/감쇠로
지지하고, 불평형(unbalance)에 의한 축 회전 진동 + 고장 특성주파수의 주기적 충격력을
가한 운동방정식을 내부 적분한다. 출력은 가속도(진동) 신호.

  m x'' + c x' + k x = F_unbalance(t) + F_fault(t)
  k = (2π f_res)² m,   c = 2 ζ √(km)            # f_res = 구조 공진(≈3kHz)
  F_fault: 특성주파수 1/f_c 주기의 충격 임펄스 (severity 스케일, BPFI는 축 AM)

⚠️ 이 파일은 FMU 내부에서 독립 실행되므로 프로젝트 모듈을 import하지 않는다(self-contained).

빌드: pythonfmu build -f bearing_rotor_slave.py   →  BearingRotor.fmu
"""
import math

from pythonfmu import Fmi2Causality, Fmi2Slave, Fmi2Variability, Integer, Real

# 고장 인덱스 → 이름
_FAULTS = {0: "normal", 1: "BPFO", 2: "BPFI", 3: "BSF"}


class BearingRotor(Fmi2Slave):
    author = "digital-twin-equipment-sim"
    description = "Rotor-bearing vibration model (FMI 2.0 CoSimulation)"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # --- 파라미터 (FMI parameter, fixed) ---
        self.rpm = 1797.0            # 축 회전수
        self.fault = 0               # 0 normal,1 BPFO,2 BPFI,3 BSF
        self.severity = 0.8          # 고장 심각도 0~1
        self.n_balls = 9.0           # 베어링 기하 (SKF 6205)
        self.ball_dia = 7.94
        self.pitch_dia = 39.04
        self.resonance_hz = 3000.0   # 구조 공진
        self.damping = 0.05          # 감쇠비 ζ
        self.unbalance = 0.02        # 불평형 계수
        self.impact_accel = 2.0      # 충격당 링잉 가속도 진폭(g 수준)
        self.substeps = 10           # do_step 내부 적분 분할

        # --- 출력 ---
        self.acceleration = 0.0      # 진동 가속도 (주 출력)
        self.angle = 0.0             # 축 회전각

        # --- 내부 상태 ---
        self._x = 0.0
        self._v = 0.0
        self._t = 0.0
        self._next_impact = -1.0

        self.register_variable(Real("rpm", causality=Fmi2Causality.parameter,
                                    variability=Fmi2Variability.fixed))
        self.register_variable(Integer("fault", causality=Fmi2Causality.parameter,
                                       variability=Fmi2Variability.fixed))
        self.register_variable(Real("severity", causality=Fmi2Causality.parameter,
                                    variability=Fmi2Variability.fixed))
        for p in ("n_balls", "ball_dia", "pitch_dia", "resonance_hz",
                  "damping", "unbalance", "impact_accel"):
            self.register_variable(Real(p, causality=Fmi2Causality.parameter,
                                        variability=Fmi2Variability.fixed))
        self.register_variable(Real("acceleration", causality=Fmi2Causality.output))
        self.register_variable(Real("angle", causality=Fmi2Causality.output))

    # 베어링 특성주파수 [Hz]
    def _fault_freq(self):
        fr = self.rpm / 60.0
        ratio = (self.ball_dia / self.pitch_dia)
        if self.fault == 1:    # BPFO
            return self.n_balls / 2.0 * fr * (1.0 - ratio)
        if self.fault == 2:    # BPFI
            return self.n_balls / 2.0 * fr * (1.0 + ratio)
        if self.fault == 3:    # BSF
            return self.pitch_dia / (2.0 * self.ball_dia) * fr * (1.0 - ratio**2)
        return 0.0

    def enter_initialization_mode(self):
        self._x = self._v = self._t = 0.0
        fc = self._fault_freq()
        self._next_impact = (1.0 / fc) if fc > 0 else -1.0

    def do_step(self, current_time, step_size):
        m = 1.0
        omega_n = 2.0 * math.pi * self.resonance_hz
        k = omega_n * omega_n * m
        c = 2.0 * self.damping * omega_n * m
        omega = 2.0 * math.pi * self.rpm / 60.0
        fc = self._fault_freq()
        period = (1.0 / fc) if fc > 0 else 0.0

        dt = step_size / self.substeps
        # 충격 1회가 만드는 속도 킥: 링잉 가속도 진폭 ≈ Δv·ω_n
        dv0 = self.impact_accel / omega_n
        a = self.acceleration
        for _ in range(self.substeps):
            t = self._t
            # 고장 충격 = 순간 속도 킥 (가속도계는 구조 응답=감쇠 링잉을 측정)
            if period > 0.0 and t >= self._next_impact:
                dv = self.severity * dv0
                if self.fault == 2:   # 내륜: 축 회전 진폭변조
                    dv *= 1.0 + 0.6 * math.cos(omega * t)
                self._v += dv
                self._next_impact += period
            # 불평형 강제력 (축 회전 1차 성분)
            F = self.unbalance * omega * omega * math.cos(omega * t)
            # 반암시적(symplectic) 오일러
            a = (F - c * self._v - k * self._x) / m
            self._v += a * dt
            self._x += self._v * dt
            self._t += dt

        self.acceleration = a
        self.angle = (omega * self._t) % (2.0 * math.pi)
        return True


if __name__ == "__main__":
    # 로컬 점검 (FMU 빌드 없이 슬레이브 로직만)
    s = BearingRotor(instance_name="t")
    s.fault = 1; s.severity = 0.8
    s.enter_initialization_mode()
    fs = 12000
    acc = []
    for i in range(fs):
        s.do_step(i / fs, 1.0 / fs)
        acc.append(s.acceleration)
    import statistics
    print(f"fault={_FAULTS[s.fault]} fc={s._fault_freq():.1f}Hz "
          f"rms={statistics.pstdev(acc):.3e} n={len(acc)}")
