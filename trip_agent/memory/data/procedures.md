1. Resolve every place before calculating a route; ask the user when geocoding is ambiguous.
2. Check opening hours before deciding the visit order. Unknown hours stay unknown.
3. Apply the configured traffic buffer to every driving leg.
4. When a trip is infeasible, evaluate optional-stop changes first.
5. Never remove or demote a must-visit stop without explicit user approval.
6. Verify every proposed or final plan with check_feasibility.
