/*
 *   Creation Date: <1999/11/07 19:02:11 samuel>
 *   Time-stamp: <2004/01/07 19:42:36 samuel>
 *
 *	<ofmem.c>
 *
 *	OF Memory manager
 *
 *   Copyright (C) 1999-2004 Samuel Rydh (samuel@ibrium.se)
 *   Copyright (C) 2004 Stefan Reinauer
 *
 *   This program is free software; you can redistribute it and/or
 *   modify it under the terms of the GNU General Public License
 *   as published by the Free Software Foundation
 *
 */

#include "config.h"
#include "libopenbios/bindings.h"
#include "libc/string.h"
#include "libopenbios/ofmem.h"
#include "kernel.h"
#include "mmutypes.h"
#include "asm/processor.h"
#include "boot-layout.h"

#define BIT(n)		(1U << (31 - (n)))

#define SLB_VSID_SHIFT 12

/* called from assembly */
extern void dsi_exception(void);
extern void isi_exception(void);
extern void setup_mmu(unsigned long code_base);

static void hash_page(unsigned long ea, phys_addr_t phys, ucell mode);
static void unhash_page(unsigned long ea);

/*
 * From Apple's BootX source comments:
 *
 *  96 MB map (currently unused - 4363357 tracks re-adoption)
 * 00000000 - 00003FFF  : Exception Vectors
 * 00004000 - 03FFFFFF  : Kernel Image, Boot Struct and Drivers (~64 MB)
 * 04000000 - 04FFFFFF  : File Load Area (16 MB)   [80 MB]
 * 05000000 - 053FFFFF  : FS Cache    (4 MB)       [84 MB]
 * 05400000 - 055FFFFF  : Malloc Zone (2 MB)       [86 MB]
 * 05600000 - 057FFFFF  : BootX Image (2 MB)       [88 MB]
 * 05800000 - 05FFFFFF  : Unused/OF   (8 MB)       [96 MB]
 *
 */

#define OF_CODE_START	0xfff00000UL
#define OF_CODE_SIZE    BOOT_ROM_SIZE
/* Both QEMU PPC linker scripts reserve this hole for NewWorld NVRAM. */
#define OF_NVRAM_START  0xfff04000UL
#define OF_NVRAM_SIZE   0x00004000UL
#define OF_NVRAM_OFFSET (OF_NVRAM_START - OF_CODE_START)
#define OF_NVRAM_END    (OF_NVRAM_START + OF_NVRAM_SIZE)
#define IO_BASE			0x80000000UL

#define HASH_BITS       BOOT_HASH_BITS
#define HASH_SIZE       BOOT_HASH_SIZE
#define OFMEM_SIZE      BOOT_HEAP_SIZE

#define	SEGR_USER		BIT(2)
#define SEGR_BASE		0x0400

static inline unsigned long
get_hash_base(void)
{
    return (mfsdr1() & SDR1_HTABORG_MASK);
}

/* SDR1 is client-visible; the boot allocations must remain stationary. */
static unsigned long firmware_hash_base;

static inline unsigned long
get_boot_hash_base(void)
{
    unsigned long base;

    if (mfmsr() & MSR_DR)
        return firmware_hash_base;

    /* Reset and real-mode exceptions already use SPRG0 as stack top. */
    asm volatile("mfsprg0 %0" : "=r"(base));
    return base;
}

static inline unsigned long
get_rom_base(void)
{
    ofmem_t *ofmem = ofmem_arch_get_private();
    return ofmem->ramsize - OF_CODE_SIZE;
}

static unsigned long
get_ram_top(void)
{
    return get_boot_hash_base() - (BOOT_EXCEPTION_STACK_SIZE + BOOT_STACK_SIZE +
                                   BOOT_CLIENT_STACK_SIZE) - OFMEM_SIZE;
}

static unsigned long get_heap_top(void)
{
    return get_boot_hash_base() - (BOOT_EXCEPTION_STACK_SIZE + BOOT_STACK_SIZE +
                                   BOOT_CLIENT_STACK_SIZE);
}

static inline size_t ALIGN_SIZE(size_t x, size_t a)
{
    return (x + a - 1) & ~(a - 1);
}

ofmem_t* ofmem_arch_get_private(void)
{
    return (ofmem_t*)cell2pointer(get_heap_top() - OFMEM_SIZE);
}

void* ofmem_arch_get_malloc_base(void)
{
    return (char*)ofmem_arch_get_private() + ALIGN_SIZE(sizeof(ofmem_t), 4);
}

ucell ofmem_arch_get_heap_top(void)
{
    return get_heap_top();
}

ucell ofmem_arch_get_virt_top(void)
{
    return IO_BASE;
}

void ofmem_arch_unmap_pages(ucell virt, ucell size)
{
    ucell offset;

    for (offset = 0; offset < size; offset += PAGE_SIZE) {
        unhash_page(virt + offset);
    }
}

void ofmem_arch_map_pages(phys_addr_t phys, ucell virt, ucell size, ucell mode)
{
    ucell offset;

    for (offset = 0; offset < size; offset += PAGE_SIZE) {
        hash_page(virt + offset, phys + offset, mode);
    }
}

ucell ofmem_arch_get_iomem_base(void)
{
    /* Currently unused */
    return 0;
}

ucell ofmem_arch_get_iomem_top(void)
{
    /* Currently unused */
    return 0;
}

retain_t *ofmem_arch_get_retained(void)
{
    /* not implemented */
    return NULL;
}

int ofmem_arch_get_physaddr_cellsize(void)
{
#ifdef CONFIG_PPC64
    return 2;
#else
    return 1;
#endif
}

int ofmem_arch_encode_physaddr(ucell *p, phys_addr_t value)
{
    int n = 0;
#ifdef CONFIG_PPC64
    p[n++] = value >> 32;
#endif
    p[n++] = value;
    return n;
}

/* Return size of a single MMU package translation property entry in cells */
int ofmem_arch_get_translation_entry_size(void)
{
    return 3 + ofmem_arch_get_physaddr_cellsize();
}

/* Generate translation property entry for PPC.
 * According to the platform bindings for PPC
 * (http://www.openfirmware.org/1275/bindings/ppc/release/ppc-2_1.html#REF34579)
 * a translation property entry has the following layout:
 *
 *      virtual address
 *      length
 *      physical address
 *      mode
 */
void ofmem_arch_create_translation_entry(ucell *transentry, translation_t *t)
{
    int i = 0;

    transentry[i++] = t->virt;
    transentry[i++] = t->size;
    i += ofmem_arch_encode_physaddr(&transentry[i], t->phys);
    transentry[i++] = t->mode;
}

/* Return the size of a memory available entry given the phandle in cells */
int ofmem_arch_get_available_entry_size(phandle_t ph)
{
    if (ph == s_phandle_memory) {
        return 1 + ofmem_arch_get_physaddr_cellsize();
    } else {
        return 1 + 1;
    }
}

/* Generate memory available property entry for PPC */
void ofmem_arch_create_available_entry(phandle_t ph, ucell *availentry, phys_addr_t start, ucell size)
{
    int i = 0;

    if (ph == s_phandle_memory) {
        i += ofmem_arch_encode_physaddr(availentry, start);
    } else {
	availentry[i++] = start;
    }
    
    availentry[i] = size;
}

/************************************************************************/
/*	OF private allocations						*/
/************************************************************************/

/*
 * The PROM ends at 2^32. Never form its exclusive end in an unsigned
 * long: on PPC32 that wraps to zero and excludes every firmware address.
 */
static int
nvram_aperture_address(unsigned long va)
{
    return va >= OF_NVRAM_START && va - OF_NVRAM_START < OF_NVRAM_SIZE;
}

static int
firmware_address(unsigned long va)
{
    return va >= OF_CODE_START && va - OF_CODE_START < OF_CODE_SIZE &&
           !nvram_aperture_address(va);
}

/* Private functions for mapping between physical/virtual addresses */
phys_addr_t
va2pa(unsigned long va)
{
    if (firmware_address(va)) {
        return (phys_addr_t)get_rom_base() + (va - OF_CODE_START);
    }
    return (phys_addr_t)va;
}

unsigned long
pa2va(phys_addr_t pa)
{
    phys_addr_t base = get_rom_base();

    if (pa >= base && pa - base < OF_CODE_SIZE) {
        unsigned long va = OF_CODE_START + (unsigned long)(pa - base);

        if (firmware_address(va)) {
            return va;
        }
    }
    return (unsigned long)pa;
}

void *
malloc(size_t size)
{
    return ofmem_malloc(size);
}

void
free(void *ptr)
{
    ofmem_free(ptr);
}

void *
realloc(void *ptr, size_t size)
{
    return ofmem_realloc(ptr, size);
}


/************************************************************************/
/*	misc								*/
/************************************************************************/

ucell ofmem_arch_default_translation_mode(phys_addr_t phys)
{
    /* XXX: Guard bit not set as it should! */
    if (phys < IO_BASE)
        return 0x02;	/*0xa*/	/* wim GxPp */
    return 0x6a;		/* WIm GxPp, I/O */
}

ucell ofmem_arch_io_translation_mode(phys_addr_t phys)
{
    return 0x6a;		/* WIm GxPp, I/O */
}

/************************************************************************/
/*	page fault handler						*/
/************************************************************************/

static phys_addr_t
ea_to_phys(unsigned long ea, ucell *mode)
{
    phys_addr_t phys;

    if (nvram_aperture_address(ea)) {
        *mode = ofmem_arch_io_translation_mode(ea);
        return ea;
    }

    if (firmware_address(ea)) {
        /* ROM into RAM */
        *mode = 0x02;
        return va2pa(ea);
    }

    phys = ofmem_translate(ea, mode);
    if (phys == -1) {
        phys = ea;
        *mode = ofmem_arch_default_translation_mode(phys);

        /* print_virt_range(); */
        /* print_phys_range(); */
        /* print_trans(); */
    }
    return phys;
}

/* Converts a global variable (from .data or .bss) into a pointer that
   can be accessed from real mode */
static void *
global_ptr_real(void *p)
{
    return (void*)((uintptr_t)p - OF_CODE_START + get_rom_base());
}

/* Return the next slot to evict, in the range of [0..7] */
static int
next_evicted_slot(void)
{
    static int next_grab_slot;
    int *next_grab_slot_va;
    int r;

    next_grab_slot_va = global_ptr_real(&next_grab_slot);
    r = *next_grab_slot_va;
    *next_grab_slot_va = (r + 1) % 8;

    return r;
}

#if defined(__powerpc64__) || defined(CONFIG_PPC_64BITSUPPORT)
static void
hash_page_64(unsigned long ea, phys_addr_t phys, ucell mode)
{
    uint64_t vsid_mask, page_mask, pgidx, hash;
    uint64_t htab_mask, mask, avpn;
    unsigned long pgaddr;
    int i, found;
    unsigned int vsid, vsid_sh, sdr_sh, sdr_mask;
    unsigned long sdr;
    mPTE_64_t *pp;

    vsid = (ea >> 28) + SEGR_BASE;
    vsid_sh = 7;
    vsid_mask = 0x00003FFFFFFFFF80ULL;
    sdr = mfsdr1();
    sdr_sh = 18;
    sdr_mask = 0x3FF80;
    page_mask = 0x0FFFFFFF; // XXX correct?
    pgidx = (ea & page_mask) >> PAGE_SHIFT;
    avpn = (vsid << 12) | ((pgidx >> 4) & 0x0F80);

    hash = ((vsid ^ pgidx) << vsid_sh) & vsid_mask;
    htab_mask = 0x0FFFFFFF >> (28 - (sdr & 0x1F));
    mask = (htab_mask << sdr_sh) | sdr_mask;
    pgaddr = (sdr & SDR1_HTABORG_MASK) | (hash & mask);
    pp = (mPTE_64_t *)pgaddr;

    /* replace old translation */
    for (found = 0, i = 0; !found && i < 8; i++)
        if (pp[i].v && pp[i].avpn == (avpn >> 7))
            found = 1;

    /* otherwise use a free slot */
    if (!found) {
        for (i = 0; !found && i < 8; i++)
            if (!pp[i].v)
                found = 1;
    }

    /* out of slots, just evict one */
    if (!found)
        i = next_evicted_slot() + 1;
    i--;
    {
    mPTE_64_t p = {
        // .avpn_low = avpn,
        .avpn = avpn >> 7,
        .h = 0,
        .v = 1,

        .rpn = (phys & ~0xfffUL) >> 12,
        .r = mode & (1 << 8) ? 1 : 0,
        .c = mode & (1 << 7) ? 1 : 0,
        .w = mode & (1 << 6) ? 1 : 0,
        .i = mode & (1 << 5) ? 1 : 0,
        .m = mode & (1 << 4) ? 1 : 0,
        .g = mode & (1 << 3) ? 1 : 0,
        .n = mode & (1 << 2) ? 1 : 0,
        .pp = mode & 3,
    };
    pp[i] = p;
    }

    asm volatile("tlbie %0" :: "r"(ea));
}

static void
unhash_page_64(unsigned long ea)
{
    uint64_t vsid_mask, page_mask, pgidx, hash;
    uint64_t htab_mask, mask, avpn;
    unsigned long pgaddr;
    int i;
    unsigned int vsid, vsid_sh, sdr_sh, sdr_mask;
    unsigned long sdr;
    mPTE_64_t *pp;

    vsid = (ea >> 28) + SEGR_BASE;
    vsid_sh = 7;
    vsid_mask = 0x00003FFFFFFFFF80ULL;
    sdr = mfsdr1();
    sdr_sh = 18;
    sdr_mask = 0x3FF80;
    page_mask = 0x0FFFFFFF;
    pgidx = (ea & page_mask) >> PAGE_SHIFT;
    avpn = (vsid << 12) | ((pgidx >> 4) & 0x0F80);

    hash = ((vsid ^ pgidx) << vsid_sh) & vsid_mask;
    htab_mask = 0x0FFFFFFF >> (28 - (sdr & 0x1F));
    mask = (htab_mask << sdr_sh) | sdr_mask;
    pgaddr = (sdr & SDR1_HTABORG_MASK) | (hash & mask);
    pp = (mPTE_64_t *)pgaddr;

    for (i = 0; i < 8; i++) {
        if (pp[i].v && pp[i].avpn == (avpn >> 7)) {
            pp[i].v = 0;
            break;
        }
    }

    asm volatile("sync" ::: "memory");
    asm volatile("tlbie %0" :: "r"(ea));
    asm volatile("sync" ::: "memory");
}

#endif /* native or bridge PPC64 */

#ifndef __powerpc64__
static void
hash_page_32(unsigned long ea, phys_addr_t phys, ucell mode)
{
    volatile uint32_t *upte;
    unsigned long cmp, hash1;
    int i, vsid, found;

    vsid = (ea >> 28) + SEGR_BASE;
    cmp = BIT(0) | (vsid << 7) | ((ea & 0x0fffffff) >> 22);

    hash1 = vsid;
    hash1 ^= (ea >> 12) & 0xffff;
    hash1 &= (((mfsdr1() & 0x1ff) << 16) | 0xffff) >> 6;

    upte = (volatile uint32_t *)(get_hash_base() + (hash1 << 6));

    /* replace old translation */
    for (found = 0, i = 0; !found && i < 8; i++)
        if (cmp == upte[i*2])
            found = 1;

    /* otherwise use a free slot */
    if (!found) {
        for (i = 0; !found && i < 8; i++)
            if (!(upte[i * 2] & BIT(0)))
                found = 1;
    }

    /* out of slots, just evict one */
    if (!found)
        i = next_evicted_slot() + 1;
    i--;
    /*
     * Publish the valid bit last. A hardware hash lookup must never
     * observe a new effective page paired with an old physical page.
     */
    upte[i * 2] = 0;
    asm volatile("sync" ::: "memory");
    upte[i * 2 + 1] = (phys & ~0xfffUL) | mode;
    asm volatile("sync" ::: "memory");
    upte[i * 2] = cmp;
    asm volatile("sync" ::: "memory");
    asm volatile("tlbie %0" :: "r"(ea) : "memory");
    asm volatile("sync" ::: "memory");
}
 
static void
unhash_page_32(unsigned long ea)
{
    unsigned long *upte, cmp, hash1;
    int i, vsid;
    mPTE_t *pp;

    vsid = (ea >> 28) + SEGR_BASE;
    cmp = BIT(0) | (vsid << 7) | ((ea & 0x0fffffff) >> 22);

    hash1 = vsid;
    hash1 ^= (ea >> 12) & 0xffff;
    hash1 &= (((mfsdr1() & 0x1ff) << 16) | 0xffff) >> 6;

    pp = (mPTE_t *)(get_hash_base() + (hash1 << 6));
    upte = (unsigned long *)pp;

    for (i = 0; i < 8; i++) {
        if (cmp == upte[i * 2]) {
            upte[i * 2] = 0;
            break;
        }
    }

    asm volatile("sync" ::: "memory");
    asm volatile("tlbie %0" :: "r"(ea));
    asm volatile("sync" ::: "memory");
}
#endif /* !__powerpc64__ */

static int is_ppc64(void)
{
#ifdef __powerpc64__
    return 1;
#elif defined(CONFIG_PPC_64BITSUPPORT)
    /* Match the 64-bit CPU families supported by ppc_defs in init.c. */
    switch (mfpvr() & 0xffff0000U) {
    case 0x00350000U: /* POWER4 */
    case 0x00390000U: /* 970, early 970FX */
    case 0x003c0000U: /* 970FX */
        return 1;
    default:
        return 0;
    }
#else
    return 0;
#endif
}

/* XXX Remove these ugly constructs when legacy 64-bit support is dropped. */
static void hash_page(unsigned long ea, phys_addr_t phys, ucell mode)
{
#ifdef __powerpc64__
    hash_page_64(ea, phys, mode);
#elif defined(CONFIG_PPC_64BITSUPPORT)
    if (is_ppc64())
        hash_page_64(ea, phys, mode);
    else
        hash_page_32(ea, phys, mode);
#else
    hash_page_32(ea, phys, mode);
#endif
}

static void unhash_page(unsigned long ea)
{
#ifdef __powerpc64__
    unhash_page_64(ea);
#elif defined(CONFIG_PPC_64BITSUPPORT)
    if (is_ppc64())
        unhash_page_64(ea);
    else
        unhash_page_32(ea);
#else
    unhash_page_32(ea);
#endif
}

void
dsi_exception(void)
{
    unsigned long dar, dsisr;
    ucell mode;
    phys_addr_t phys;

    asm volatile("mfdar %0" : "=r" (dar) : );
    asm volatile("mfdsisr %0" : "=r" (dsisr) : );

    phys = ea_to_phys(dar, &mode);
    hash_page(dar, phys, mode);
}

void
isi_exception(void)
{
    unsigned long nip, srr1;
    ucell mode;
    phys_addr_t phys;

    asm volatile("mfsrr0 %0" : "=r" (nip) : );
    asm volatile("mfsrr1 %0" : "=r" (srr1) : );

    phys = ea_to_phys(nip, &mode);
    hash_page(nip, phys, mode);
}

/*
 * Power ISA 2.x has deleted the rfi instruction and rfid shoud be
 * used instead on cpus following this instruction set or later.
 *
 * OpenBIOS 32bits is compiled to use rfi. But, when it runs on a
 * Power ISA 2.x cpu (a 970 for instance), we need to replace the rfi
 * instructions with rfid in the vectors' memory section. Else we
 * won't go any futher than the first exception ...
 */
#define RFI     0x4c000064
#define RFID    0x4c000024

extern char __vectors[];
extern char __vectors_end[];
extern char __rom_vectors_end[], __rom_text_start[], __rom_text_end[];
extern char _bss[], _ebss[];

static void patch_rfi(void)
{
#if defined(CONFIG_PPC_64BITSUPPORT) && !defined(__powerpc64__)
    uint32_t* ptr;
    uint32_t* vec_start = (uint32_t*) 0x100UL;
    uint32_t* vec_end = (uint32_t*) (__vectors_end - __vectors);

    if (!is_ppc64())
        return;

    for (ptr = vec_start; ptr != vec_end; ptr++)  {
        if (*ptr == RFI)
            *ptr = RFID;
    }
    flush_icache_range((char*) vec_start , (char*) vec_end);
#endif
}

/************************************************************************/
/*	init / cleanup							*/
/************************************************************************/

static void copy_rom_shadow(char *ram, const char *rom,
                            size_t bss_start, size_t bss_end,
                            size_t vectors_end, size_t text_start,
                            size_t text_end)
{
    const size_t nvram_end = OF_NVRAM_OFFSET + OF_NVRAM_SIZE;

    /* Neither the device aperture nor NOLOAD BSS is ROM data. */
    memcpy(ram, rom, OF_NVRAM_OFFSET);
    memset(ram + OF_NVRAM_OFFSET, 0, OF_NVRAM_SIZE);
    memcpy(ram + nvram_end, rom + nvram_end, bss_start - nvram_end);
    memset(ram + bss_start, 0, bss_end - bss_start);
    memcpy(ram + bss_end, rom + bss_end, OF_CODE_SIZE - bss_end);

    /* Real-mode addresses name the RAM backing before relocation. */
    flush_icache_range(ram, ram + vectors_end);
    flush_icache_range(ram + text_start, ram + text_end);
    flush_icache_range(ram + OF_CODE_SIZE - 4, ram + OF_CODE_SIZE);
}

static void reset_g4_boot_mmu(void)
{
    unsigned int version = mfpvr() >> 16;
    unsigned long ea, hid0;
    int high_bats = 0;

    switch (version) {
    case 0x000c: /* MPC7400 */
    case 0x800c: /* MPC7410 */
    case 0x8000: /* MPC7450/7451/7441 */
        break;
    case 0x8001: /* MPC7455/7445 */
    case 0x8002: /* MPC7457/7447 */
    case 0x8003: /* MPC7447A */
    case 0x8004: /* MPC7448/e600 */
        /* Only these families implement HID0[HIGH_BAT_EN]. Never access
         * the high SPRs on earlier G4s or while the pairs are disabled. */
        asm volatile("mfspr %0, 1008" : "=r" (hid0));
        high_bats = !!(hid0 & HID0_74XX_HIGH_BAT_EN);
        break;
    default:
        return;
    }

    /* BAT and TLB contents are undefined at reset. Disable BAT hits
     * before installing the hash mappings for the RAM shadow. */
    asm volatile("sync" ::: "memory");
    mtspr(S_IBAT0U, 0UL);
    mtspr(S_IBAT1U, 0UL);
    mtspr(S_IBAT2U, 0UL);
    mtspr(S_IBAT3U, 0UL);
    mtspr(S_DBAT0U, 0UL);
    mtspr(S_DBAT1U, 0UL);
    mtspr(S_DBAT2U, 0UL);
    mtspr(S_DBAT3U, 0UL);
    if (high_bats) {
        mtspr(S_IBAT4U, 0UL);
        mtspr(S_IBAT5U, 0UL);
        mtspr(S_IBAT6U, 0UL);
        mtspr(S_IBAT7U, 0UL);
        mtspr(S_DBAT4U, 0UL);
        mtspr(S_DBAT5U, 0UL);
        mtspr(S_DBAT6U, 0UL);
        mtspr(S_DBAT7U, 0UL);
    }
    asm volatile("sync; isync" ::: "memory");

    /* The G4/e600 families use indexed tlbie; do not rely on tlbia. */
    for (ea = 0; ea < 64 * BOOT_PAGE_SIZE; ea += BOOT_PAGE_SIZE)
        asm volatile("tlbie %0" :: "r" (ea) : "memory");
    asm volatile("sync; tlbsync; sync; isync" ::: "memory");
}

void
setup_mmu(unsigned long ramsize)
{
    ofmem_t *ofmem;
#ifndef __powerpc64__
    unsigned long sr_base;
#endif
    unsigned long hash_base;
    unsigned long hash_mask = ~((unsigned long)BOOT_HASH_ALIGN - 1);
    int i;

    /* Reset boot translations while MSR[IR,DR] are still clear. */
    reset_g4_boot_mmu();

    /* SDR1: Storage Description Register 1 */

    hash_base = (ramsize - OF_CODE_SIZE - HASH_SIZE) & hash_mask;
    memset((void *)hash_base, 0, HASH_SIZE);
    if (is_ppc64())
        mtsdr1(hash_base | MAX(HASH_BITS - 17, 0));
    else
        mtsdr1(hash_base | ((HASH_SIZE - 1) >> 16));

#ifdef __powerpc64__

    /* Segment Lookaside Buffer */

    slbia(); /* Invalidate all SLBs except SLB 0 */
    for (i = 0; i < 16; i++) {
        unsigned long rs = (0x400 + i) << SLB_VSID_SHIFT;
        unsigned long rb = ((unsigned long)i << 28) | (1 << 27) | i;
        slbmte(rs, rb);
    }

#else

    /* Segment Register */

    sr_base = SEGR_USER | SEGR_BASE ;
    for (i = 0; i < 16; i++) {
        unsigned long j = (unsigned long)i << 28;
        asm volatile("mtsrin %0,%1" :: "r" (sr_base + i), "r" (j));
    }

#endif

    ofmem = ofmem_arch_get_private();
    memset(ofmem, 0, sizeof(ofmem_t));
    ofmem->ramsize = ramsize;

    copy_rom_shadow((char *)get_rom_base(), (const char *)OF_CODE_START,
                    (uintptr_t)_bss - OF_CODE_START,
                    (uintptr_t)_ebss - OF_CODE_START,
                    (uintptr_t)__rom_vectors_end - OF_CODE_START,
                    (uintptr_t)__rom_text_start - OF_CODE_START,
                    (uintptr_t)__rom_text_end - OF_CODE_START);

    patch_rfi();

    /*
     * The linked firmware, including its mutable Forth dictionary, initially
     * executes from the physical PROM window.  Once translation is enabled,
     * the same virtual addresses must resolve to the writable copy at the top
     * of RAM.  Preinstall every firmware PTE so the first post-MMU dictionary
     * store cannot fall through to QEMU's read-only PROM region.
     */
    for (i = 0; i < OF_CODE_SIZE; i += PAGE_SIZE) {
        unsigned long ea = OF_CODE_START + i;

        if (nvram_aperture_address(ea)) {
            hash_page(ea, ea, ofmem_arch_io_translation_mode(ea));
        } else {
            hash_page(ea, get_rom_base() + i, 0x02);
        }
    }

    /*
     * Return on the initial physical RAM stack in either CPU mode.
     * Map the startup stacks before enabling relocation so the first
     * stack access does not depend on a DSI handler.
     */
    {
        unsigned long addr;

        for (addr = hash_base - (BOOT_EXCEPTION_STACK_SIZE + BOOT_STACK_SIZE);
             addr < hash_base; addr += PAGE_SIZE) {
            hash_page(addr, addr, 0x02);
        }
    }

    /*
     * Complete page-table and RAM-copy stores before enabling relocation.
     * Synchronize the instruction stream and prevent compiler memory
     * operations from moving across the real-to-translated transition.
     */
    asm volatile("sync" ::: "memory");
    mtmsr(mfmsr() | MSR_IR | MSR_DR);
    asm volatile("isync" ::: "memory");
    /* Store in the writable firmware shadow, not the physical PROM. */
    firmware_hash_base = hash_base;
}

void
ofmem_init(void)
{
    ofmem_t *ofmem = ofmem_arch_get_private();

    /* Mark the first 4 pages as non-free */
    ofmem_claim_phys(0, 4 * PAGE_SIZE, 0);
    ofmem_claim_virt(0, 4 * PAGE_SIZE, 0);

    /* Reserve the original boot allocations, regardless of live SDR1. */
    ofmem_claim_phys(get_ram_top(), get_boot_hash_base() + HASH_SIZE - get_ram_top(), 0);
    ofmem_claim_virt(get_ram_top(), get_boot_hash_base() + HASH_SIZE - get_ram_top(), 0);
    ofmem_map(get_ram_top(), get_ram_top(), get_boot_hash_base() + HASH_SIZE - get_ram_top(), 0);
    
    /* Map the OpenBIOS ROM in RAM copy */
    ofmem_claim_phys(ofmem->ramsize - OF_CODE_SIZE, OF_CODE_SIZE, 0);
    ofmem_claim_virt(OF_CODE_START, OF_CODE_SIZE, 0);
    /* Keep the reserved device aperture out of the RAM shadow. */
    ofmem_map(get_rom_base(), OF_CODE_START, OF_NVRAM_OFFSET, 0x02);
    ofmem_map(OF_NVRAM_START, OF_NVRAM_START, OF_NVRAM_SIZE,
              ofmem_arch_io_translation_mode(OF_NVRAM_START));
    ofmem_map(get_rom_base() + OF_NVRAM_OFFSET + OF_NVRAM_SIZE,
              OF_NVRAM_END,
              OF_CODE_SIZE - OF_NVRAM_OFFSET - OF_NVRAM_SIZE, 0x02);
}