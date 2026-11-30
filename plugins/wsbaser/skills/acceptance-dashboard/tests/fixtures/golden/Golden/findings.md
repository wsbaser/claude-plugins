# Golden findings

## F-a1b2c3: rsk-2026-09 tax.withheld
- Case: `rsk-2026-09`
- Result path: `tax.withheld`
- Expected: 61990 (skatturinn; table 2026; retrieved 2026-01-05)
- Actual: 62490
- Where: not yet located (pure core: Acme.Payroll.Calc.Tax)
- Severity: wrong money
- Status: open

## F-d4e5f6: rsk-2026-k1 net.pay
- Case: `rsk-2026-k1`
- Result path: `net.pay`
- Expected: 300000 (skatturinn; table 2026; retrieved 2026-01-05)
- Actual: 299500
- Where: Acme.Payroll.Calc.Net line 40
- Severity: wrong money
- Status: known
