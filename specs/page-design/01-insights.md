# Insights

**Route** `/insights`

Investigate gain, return, income, net worth and allocation for a chosen portfolio scope.

## Screen and behavior

- Keep portfolio view selection and creation above the existing Performance, Income, Net worth and Allocation tabs. Chart and metric headers show the same scope, range and publication.
- Performance leads with investment gain, time-weighted return and XIRR with individual measurement windows. Report net contributions separately. Income shows received income by period. Net worth shows the published series. Allocation shows values and weights with the selected date or publication.
- Display useful empty or unavailable states per tab, including insufficient history or carried prices. Explain carried observations where users encounter them.

## Acceptance checks

- Changing scope updates the chart, metrics and dates together without mixing published versions.
- The user can distinguish time-weighted return, XIRR and investment gain from the labels and context. Carried prices have a text indicator.

## Data and implementation boundary

Reuse existing portfolio-view and published read flows. Verify the intended XIRR scope and supported chart history for each range.

[Shared design and behavior](shared.md)
