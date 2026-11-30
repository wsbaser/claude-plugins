# Open comment threads on PR 112 "E-invoicing switch and registration"

Review id: `pr-112-einvoicing`
Review title: `PR #112 "E-invoicing switch and registration"`
Code: `src/activation.py` (switches e-invoicing on and off against the Unaport provider), `src/einvoicing.py` (registers companies on the Lemon network under an id derived from the company registration number).

1. Thread by reviewer Jonas on `src/activation.py:36-42`:
   "If deactivate runs while register_party is still in flight, it sees Pending with no party_id, skips the delete, and writes Off. The activate call then returns without storing the party it just created. Unaport keeps a live party it bills us for, and we hold no record of it. Needs handling."

2. Thread by reviewer Edda on `src/einvoicing.py:25-28`:
   "deactivate and status recompute the party id from company.reg_number at call time. An admin can change reg_number through PUT /companies/{id} after activation; from then on deactivate deletes a party that does not exist and the party registered under the old number stays live and billed. Needs handling."
