#include <fuzzer/FuzzedDataProvider.h>
#include <cstdint>
#include <vector>

extern "C"
{
#include <igraph.h>
#include <igraph_sparsemat.h>
#include <igraph_arpack.h>
}

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    FuzzedDataProvider provider(data, size);

    igraph_set_error_handler(igraph_error_handler_ignore);
    igraph_set_warning_handler(igraph_warning_handler_ignore);

    igraph_integer_t n = provider.ConsumeIntegralInRange<igraph_integer_t>(2, 50);
    igraph_integer_t nzmax = provider.ConsumeIntegralInRange<igraph_integer_t>(1, n * n);

    igraph_sparsemat_t A;
    if (igraph_sparsemat_init(&A, n, n, nzmax) != IGRAPH_SUCCESS)
    {
        return 0;
    }

    int num_entries = provider.ConsumeIntegralInRange<int>(0, nzmax);
    for (int i = 0; i < num_entries; ++i)
    {
        if (provider.remaining_bytes() < sizeof(igraph_integer_t) * 2 + sizeof(igraph_real_t))
        {
            break;
        }
        igraph_integer_t row = provider.ConsumeIntegralInRange<igraph_integer_t>(0, n - 1);
        igraph_integer_t col = provider.ConsumeIntegralInRange<igraph_integer_t>(0, n - 1);
        igraph_real_t value = provider.ConsumeFloatingPoint<igraph_real_t>();
        igraph_sparsemat_entry(&A, row, col, value);
    }

    igraph_sparsemat_t A_comp;
    if (igraph_sparsemat_compress(&A, &A_comp) != IGRAPH_SUCCESS)
    {
        igraph_sparsemat_destroy(&A);
        return 0;
    }
    igraph_sparsemat_destroy(&A);

    igraph_sparsemat_t A_t, A_sym;
    if (igraph_sparsemat_transpose(&A_comp, &A_t) != IGRAPH_SUCCESS)
    {
        igraph_sparsemat_destroy(&A_comp);
        return 0;
    }
    if (igraph_sparsemat_add(&A_comp, &A_t, 1.0, 1.0, &A_sym) != IGRAPH_SUCCESS)
    {
        igraph_sparsemat_destroy(&A_comp);
        igraph_sparsemat_destroy(&A_t);
        return 0;
    }
    igraph_sparsemat_destroy(&A_comp);
    igraph_sparsemat_destroy(&A_t);

    igraph_arpack_options_t options;
    igraph_arpack_options_init(&options);
    options.n = n;
    if (n > 1)
    {
        options.nev = provider.ConsumeIntegralInRange<int>(1, n - 1);
    }
    else
    {
        options.nev = 1;
    }
    options.ncv = 0;

    const char *which_options[] = {"LA", "SA", "LM", "SM", "BE"};
    const char *which_str = provider.PickValueInArray(which_options);
    options.which[0] = which_str[0];
    options.which[1] = which_str[1];

    options.mode = provider.PickValueInArray<int>({1, 2, 3, 4});

    if (options.mode == 3)
    {
        options.sigma = provider.ConsumeFloatingPoint<igraph_real_t>();
    }

    igraph_vector_t values;
    igraph_matrix_t vectors;
    igraph_vector_init(&values, 0);
    igraph_matrix_init(&vectors, 0, 0);

    igraph_sparsemat_solve_t solvemethod = provider.PickValueInArray({IGRAPH_SPARSEMAT_SOLVE_LU,
                                                                      IGRAPH_SPARSEMAT_SOLVE_QR});

    igraph_sparsemat_arpack_rssolve(&A_sym, &options, nullptr, &values, &vectors, solvemethod);

    igraph_vector_destroy(&values);
    igraph_matrix_destroy(&vectors);
    igraph_sparsemat_destroy(&A_sym);

    IGRAPH_ASSERT(IGRAPH_FINALLY_STACK_EMPTY);

    return 0;
}
