// Hardware ray tracing test for KosmicKrisp (nps5): VK_KHR_acceleration_structure + VK_KHR_ray_query.
//   rt_test <dir with rt*.spv>
// Scene (rays start at z = -1 and go along +z unless noted):
//   BLAS A: an indexed quad of two triangles at z = 0 (x, y in [0, 1]) and a second, non-indexed geometry with one
//           triangle at z = 5. For these rays the triangles are back-facing: the sign of the determinant in Vulkan's
//           ray-triangle test is negative (the same result as lavapipe's reference, lvp_nir_ray_tracing.c).
//   BLAS B: one triangle at z = 3.   BLAS N: one triangle with a NaN vertex (inactive).
//   TLAS instances: 0 A identity (custom 5), 1 A at x + 10 (9), 2 N at x + 20 (2), 3 a null BLAS reference at x + 30,
//   4 A rotated 90 degrees about z at x + 40 (4; checks the row-major transform), 5 A at x + 50 with mask 0x01 (6),
//   6 B at x + 60 (7), 7 A at x + 70 with TRIANGLE_FLIP_FACING (8).
// Each ray checks type, t, instance id, custom index, primitive, geometry, front face, the ray flags read back and
// the object-space origin. Four shader variants: opaque / non-opaque candidates, TLAS from the descriptor / from a
// device address. Then a MODE_UPDATE rebuild of a BLAS (its triangle moved from z = 0 to z = 2) changes t from 1 to 3.
// Last, Kyty's per-dispatch pattern in ONE command buffer (oneCommandBuffer): instances written by vkCmdUpdateBuffer,
// the same TLAS built, traced, rewritten and built again, traced again; each pass must see its own instances.
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>

#define CHECK(x) do { VkResult r_ = (x); if (r_ != VK_SUCCESS) { fprintf(stderr, "%s:%d: %s = %d\n", __FILE__, __LINE__, #x, r_); exit(2); } } while (0)

static VkDevice dev;
static VkPhysicalDevice phys;
static VkQueue queue;
static VkCommandPool pool;
static const char* dir;
static PFN_vkCreateAccelerationStructureKHR pCreateAS;
static PFN_vkGetAccelerationStructureBuildSizesKHR pSizes;
static PFN_vkGetAccelerationStructureDeviceAddressKHR pAddr;
static PFN_vkCmdBuildAccelerationStructuresKHR pBuild;
static PFN_vkGetBufferDeviceAddress pBda;

static uint32_t memType(uint32_t bits, VkMemoryPropertyFlags want) {
    VkPhysicalDeviceMemoryProperties p; vkGetPhysicalDeviceMemoryProperties(phys, &p);
    for (uint32_t i = 0; i < p.memoryTypeCount; i++) if ((bits & (1u << i)) && (p.memoryTypes[i].propertyFlags & want) == want) return i;
    fprintf(stderr, "no memory type\n"); exit(2);
}
typedef struct { VkBuffer buf; VkDeviceMemory mem; void* map; VkDeviceAddress addr; VkDeviceSize size; } Buf;
static Buf mk(VkDeviceSize size, VkBufferUsageFlags usage) {
    Buf b = {0}; b.size = size;
    VkBufferCreateInfo ci = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, NULL, 0, size, usage | VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT, VK_SHARING_MODE_EXCLUSIVE};
    CHECK(vkCreateBuffer(dev, &ci, NULL, &b.buf));
    VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, b.buf, &mr);
    VkMemoryAllocateFlagsInfo fi = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO, NULL, VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT};
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, &fi, mr.size, memType(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)};
    CHECK(vkAllocateMemory(dev, &ai, NULL, &b.mem)); CHECK(vkBindBufferMemory(dev, b.buf, b.mem, 0));
    CHECK(vkMapMemory(dev, b.mem, 0, VK_WHOLE_SIZE, 0, &b.map)); memset(b.map, 0, size);
    VkBufferDeviceAddressInfo di = {VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO, NULL, b.buf};
    b.addr = pBda(dev, &di);
    return b;
}
static VkShaderModule load(const char* name) {
    char path[1024]; snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE* f = fopen(path, "rb"); if (!f) { fprintf(stderr, "cannot open %s\n", path); exit(2); }
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    uint32_t* w = malloc(sz); if (fread(w, 1, sz, f) != (size_t)sz) exit(2); fclose(f);
    VkShaderModuleCreateInfo ci = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, sz, w};
    VkShaderModule m; CHECK(vkCreateShaderModule(dev, &ci, NULL, &m)); free(w); return m;
}
static VkCommandBuffer begin(void) {
    VkCommandBufferAllocateInfo cbi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, NULL, pool, VK_COMMAND_BUFFER_LEVEL_PRIMARY, 1};
    VkCommandBuffer cb; CHECK(vkAllocateCommandBuffers(dev, &cbi, &cb));
    VkCommandBufferBeginInfo bgi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, NULL, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    CHECK(vkBeginCommandBuffer(cb, &bgi));
    return cb;
}
static void submit(VkCommandBuffer cb) {
    CHECK(vkEndCommandBuffer(cb));
    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, 0, NULL, NULL, 1, &cb};
    CHECK(vkQueueSubmit(queue, 1, &si, VK_NULL_HANDLE)); CHECK(vkQueueWaitIdle(queue));
    vkFreeCommandBuffers(dev, pool, 1, &cb);
}
static void barrier(VkCommandBuffer cb, VkPipelineStageFlags dst_stage, VkAccessFlags dst) {
    VkMemoryBarrier mb = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR | VK_ACCESS_HOST_WRITE_BIT, dst};
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR | VK_PIPELINE_STAGE_HOST_BIT, dst_stage, 0, 1, &mb, 0, NULL, 0, NULL);
}

typedef struct { VkAccelerationStructureKHR as; Buf store; VkDeviceAddress addr; } AS;
static AS mkAS(VkAccelerationStructureTypeKHR type, VkDeviceSize size) {
    AS a; a.store = mk(size, VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR);
    VkAccelerationStructureCreateInfoKHR ci = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_CREATE_INFO_KHR, NULL, 0, a.store.buf, 0, size, type};
    CHECK(pCreateAS(dev, &ci, NULL, &a.as));
    VkAccelerationStructureDeviceAddressInfoKHR di = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_DEVICE_ADDRESS_INFO_KHR, NULL, a.as};
    a.addr = pAddr(dev, &di); return a;
}

// A bottom-level structure from up to two triangle geometries (indexed when idx != NULL), built and waited for.
typedef struct { Buf vb, ib; uint32_t nverts, nprims; int indexed; } Geo;
static Geo geo(const float* v, uint32_t nverts, const uint32_t* idx, uint32_t nprims) {
    Geo g = {0}; g.nverts = nverts; g.nprims = nprims; g.indexed = idx != NULL;
    g.vb = mk(nverts * 12, VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR);
    memcpy(g.vb.map, v, nverts * 12);
    if (idx) {
        g.ib = mk(nprims * 12, VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR);
        memcpy(g.ib.map, idx, nprims * 12);
    }
    return g;
}
typedef struct { AS as; Buf scratch; VkAccelerationStructureGeometryKHR geoms[2]; VkAccelerationStructureBuildRangeInfoKHR ranges[2]; uint32_t count; VkBuildAccelerationStructureFlagsKHR flags; } Blas;
static void blasBuild(Blas* b, VkBuildAccelerationStructureModeKHR mode) {
    VkAccelerationStructureBuildGeometryInfoKHR bi = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    bi.type = VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR; bi.flags = b->flags; bi.mode = mode;
    bi.geometryCount = b->count; bi.pGeometries = b->geoms;
    bi.srcAccelerationStructure = mode == VK_BUILD_ACCELERATION_STRUCTURE_MODE_UPDATE_KHR ? b->as.as : VK_NULL_HANDLE;
    bi.dstAccelerationStructure = b->as.as; bi.scratchData.deviceAddress = (b->scratch.addr + 255) & ~255ull;
    VkCommandBuffer cb = begin();
    barrier(cb, VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR, VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR | VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR);
    const VkAccelerationStructureBuildRangeInfoKHR* pr = b->ranges;
    pBuild(cb, 1, &bi, &pr);
    submit(cb);
}
static Blas blas(const Geo* g, uint32_t count, const uint32_t* primitiveOffsets, VkBuildAccelerationStructureFlagsKHR flags) {
    Blas b; memset(&b, 0, sizeof b); b.count = count; b.flags = flags | VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
    uint32_t maxPrims[2];
    for (uint32_t i = 0; i < count; i++) {
        b.geoms[i].sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR;
        b.geoms[i].geometryType = VK_GEOMETRY_TYPE_TRIANGLES_KHR;
        b.geoms[i].flags = VK_GEOMETRY_OPAQUE_BIT_KHR;
        VkAccelerationStructureGeometryTrianglesDataKHR* t = &b.geoms[i].geometry.triangles;
        t->sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_TRIANGLES_DATA_KHR;
        t->vertexFormat = VK_FORMAT_R32G32B32_SFLOAT; t->vertexData.deviceAddress = g[i].vb.addr; t->vertexStride = 12;
        t->maxVertex = g[i].nverts - 1;
        t->indexType = g[i].indexed ? VK_INDEX_TYPE_UINT32 : VK_INDEX_TYPE_NONE_KHR;
        if (g[i].indexed) t->indexData.deviceAddress = g[i].ib.addr;
        b.ranges[i] = (VkAccelerationStructureBuildRangeInfoKHR){g[i].nprims, primitiveOffsets ? primitiveOffsets[i] : 0, 0, 0};
        maxPrims[i] = g[i].nprims;
    }
    VkAccelerationStructureBuildGeometryInfoKHR bi = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    bi.type = VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR; bi.flags = b.flags;
    bi.mode = VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR; bi.geometryCount = count; bi.pGeometries = b.geoms;
    VkAccelerationStructureBuildSizesInfoKHR sz = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    pSizes(dev, VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR, &bi, maxPrims, &sz);
    b.as = mkAS(VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR, sz.accelerationStructureSize);
    VkDeviceSize scratch = sz.buildScratchSize > sz.updateScratchSize ? sz.buildScratchSize : sz.updateScratchSize;
    b.scratch = mk(scratch + 256, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    blasBuild(&b, VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR);
    return b;
}

typedef struct { float m[3][4]; uint32_t customMask; uint32_t sbtFlags; uint64_t ref; } Inst;
static Inst inst(float tx, uint32_t custom, uint32_t mask, uint32_t flags, uint64_t ref) {
    Inst i; memset(&i, 0, sizeof i);
    i.m[0][0] = i.m[1][1] = i.m[2][2] = 1; i.m[0][3] = tx;
    i.customMask = custom | (mask << 24); i.sbtFlags = flags << 24; i.ref = ref;
    return i;
}
static AS tlas(const Inst* in, uint32_t n) {
    Buf instb = mk(n * sizeof(Inst), VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR);
    memcpy(instb.map, in, n * sizeof(Inst));
    VkAccelerationStructureGeometryKHR tg = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR};
    tg.geometryType = VK_GEOMETRY_TYPE_INSTANCES_KHR; tg.flags = VK_GEOMETRY_OPAQUE_BIT_KHR;
    tg.geometry.instances.sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_INSTANCES_DATA_KHR;
    tg.geometry.instances.data.deviceAddress = instb.addr;
    VkAccelerationStructureBuildGeometryInfoKHR ti = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    ti.type = VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR; ti.flags = VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
    ti.mode = VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR; ti.geometryCount = 1; ti.pGeometries = &tg;
    VkAccelerationStructureBuildSizesInfoKHR tsz = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    pSizes(dev, VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR, &ti, &n, &tsz);
    AS t = mkAS(VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR, tsz.accelerationStructureSize);
    Buf scratch = mk(tsz.buildScratchSize + 256, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    ti.dstAccelerationStructure = t.as; ti.scratchData.deviceAddress = (scratch.addr + 255) & ~255ull;
    VkAccelerationStructureBuildRangeInfoKHR range = {n, 0, 0, 0};
    const VkAccelerationStructureBuildRangeInfoKHR* pr = &range;
    VkCommandBuffer cb = begin();
    barrier(cb, VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR, VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR | VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR);
    pBuild(cb, 1, &ti, &pr);
    submit(cb);
    return t;
}

typedef struct { float origin[4]; float dir[4]; uint32_t flags, mask, pad[2]; } Ray;
typedef struct { uint32_t type; float t; uint32_t inst, cust, prim, geom, front; float ox, oy; } Want;
static Ray ray(float x, float y, uint32_t flags, uint32_t mask) {
    Ray r = {{x, y, -1, 0}, {0, 0, 1, 0}, flags, mask, {0, 0}}; return r;
}

static VkDescriptorSetLayout dsl;
static VkPipelineLayout layout;

// Compares the output of a trace (two uvec4 per ray, rt.comp) with the expected hits; returns the mismatch count.
static int check(const uint32_t* o, const Ray* rays, const Want* want, uint32_t n, uint32_t baseFlags, const char* label) {
    int bad = 0;
    for (uint32_t i = 0; i < n; i++) {
        const uint32_t* a = &o[i * 8];
        uint32_t type = a[0]; float tt, ox, oy; memcpy(&tt, &a[1], 4); memcpy(&ox, &a[6], 4); memcpy(&oy, &a[7], 4);
        uint32_t id = a[2] & 0xffff, cust = a[2] >> 16, prim = a[3] & 0xffff, geom = a[3] >> 16, front = a[4], flags = a[5];
        const Want* x = &want[i];
        const uint32_t wantFlags = rays[i].flags | baseFlags;
        int ok = type == x->type && flags == wantFlags &&
                 (type == 0 || (fabsf(tt - x->t) < 1e-3f && id == x->inst && cust == x->cust && prim == x->prim &&
                                geom == x->geom && front == x->front && fabsf(ox - x->ox) < 1e-3f && fabsf(oy - x->oy) < 1e-3f));
        printf("[%s] ray %2u: type %u t %.3f inst %u custom %u prim %u geom %u front %u flags 0x%x obj (%.2f, %.2f)  %s\n",
               label, i, type, tt, id, cust, prim, geom, front, flags, ox, oy, ok ? "ok" : "MISMATCH");
        bad += !ok;
    }
    return bad;
}

// Traces the rays with a shader variant; returns the mismatch count.
static int trace(const char* shader, int addr, uint32_t baseFlags, const AS* t, const Ray* rays, const Want* want, uint32_t n, const char* label) {
    Buf rb = mk(n * sizeof(Ray), VK_BUFFER_USAGE_STORAGE_BUFFER_BIT); memcpy(rb.map, rays, n * sizeof(Ray));
    Buf ob = mk(n * 32, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    VkComputePipelineCreateInfo pci = {VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    pci.stage = (VkPipelineShaderStageCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_COMPUTE_BIT, load(shader), "main"};
    pci.layout = layout; VkPipeline pipe; CHECK(vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &pci, NULL, &pipe));
    VkDescriptorPoolSize ps[2] = {{VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR, 1}, {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 2}};
    VkDescriptorPoolCreateInfo dpci = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, NULL, 0, 1, 2, ps};
    VkDescriptorPool dp; CHECK(vkCreateDescriptorPool(dev, &dpci, NULL, &dp));
    VkDescriptorSetAllocateInfo dai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, dp, 1, &dsl};
    VkDescriptorSet ds; CHECK(vkAllocateDescriptorSets(dev, &dai, &ds));
    VkWriteDescriptorSetAccelerationStructureKHR wa = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET_ACCELERATION_STRUCTURE_KHR, NULL, 1, &t->as};
    VkDescriptorBufferInfo bo = {ob.buf, 0, VK_WHOLE_SIZE}, br = {rb.buf, 0, VK_WHOLE_SIZE};
    VkWriteDescriptorSet w[3] = {
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, &wa, ds, 0, 0, 1, VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR},
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, ds, 1, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, NULL, &bo},
        {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, ds, 2, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, NULL, &br}};
    vkUpdateDescriptorSets(dev, 3, w, 0, NULL);
    VkCommandBuffer cb = begin();
    barrier(cb, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR | VK_ACCESS_SHADER_READ_BIT);
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1, &ds, 0, NULL);
    vkCmdPushConstants(cb, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, 8, &t->addr);
    vkCmdDispatch(cb, n, 1, 1);
    submit(cb);
    (void)addr;
    return check(ob.map, rays, want, n, baseFlags, label);
}

// Kyty's per-dispatch pattern (NativeRayTracing::Prepare before each patched dispatch, several per frame): in ONE
// command buffer the instances are written on the GPU (vkCmdUpdateBuffer, a KosmicKrisp meta dispatch), the same
// TLAS is built into the same structure with the same scratch, rays trace it, then the instances change and the TLAS
// is built again for a second trace. Pass 0: instance 0 = BLAS A at x + 0 (custom 21), instance 1 a null reference;
// pass 1: instance 0 null, instance 1 = A at x + 10 (custom 32). A pass that sees the other pass's instances shows
// the wrong hit: the instance writes must reach the conversion kernel, each build its trace, and the first trace must
// finish before the rebuild overwrites the structure (the barriers KosmicKrisp records for these Vulkan barriers).
static int oneCommandBuffer(uint64_t blas, const char* shader, uint32_t baseFlags, const char* label) {
    enum { NI = 2, NRAYS = 2 };
    const Inst frames[2][NI] = {
        {inst(0, 21, 0xff, 0, blas), inst(10, 22, 0xff, 0, 0)},
        {inst(0, 31, 0xff, 0, 0), inst(10, 32, 0xff, 0, blas)},
    };
    const Ray rays[NRAYS] = {ray(0.25f, 0.25f, 0, 0xff), ray(10.25f, 0.25f, 0, 0xff)};
    const Want want[2][NRAYS] = {
        {{1, 1, 0, 21, 0, 0, 0, 0.25f, 0.25f}, {0}},
        {{0}, {1, 1, 1, 32, 0, 0, 0, 0.25f, 0.25f}},
    };
    Buf instb = mk(NI * sizeof(Inst), VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR | VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    VkAccelerationStructureGeometryKHR tg = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR};
    tg.geometryType = VK_GEOMETRY_TYPE_INSTANCES_KHR; tg.flags = VK_GEOMETRY_OPAQUE_BIT_KHR;
    tg.geometry.instances.sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_INSTANCES_DATA_KHR;
    tg.geometry.instances.data.deviceAddress = instb.addr;
    VkAccelerationStructureBuildGeometryInfoKHR ti = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    ti.type = VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR; ti.flags = VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_BUILD_BIT_KHR;
    ti.mode = VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR; ti.geometryCount = 1; ti.pGeometries = &tg;
    uint32_t ni = NI;
    VkAccelerationStructureBuildSizesInfoKHR tsz = {VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
    pSizes(dev, VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR, &ti, &ni, &tsz);
    AS t = mkAS(VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR, tsz.accelerationStructureSize);
    Buf scratch = mk(tsz.buildScratchSize + 256, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    ti.dstAccelerationStructure = t.as; ti.scratchData.deviceAddress = (scratch.addr + 255) & ~255ull;
    VkAccelerationStructureBuildRangeInfoKHR range = {NI, 0, 0, 0};
    const VkAccelerationStructureBuildRangeInfoKHR* pr = &range;

    VkComputePipelineCreateInfo pci = {VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    pci.stage = (VkPipelineShaderStageCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_COMPUTE_BIT, load(shader), "main"};
    pci.layout = layout; VkPipeline pipe; CHECK(vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &pci, NULL, &pipe));
    VkDescriptorPoolSize ps[2] = {{VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR, 2}, {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 4}};
    VkDescriptorPoolCreateInfo dpci = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, NULL, 0, 2, 2, ps};
    VkDescriptorPool dp; CHECK(vkCreateDescriptorPool(dev, &dpci, NULL, &dp));
    Buf rb = mk(NRAYS * sizeof(Ray), VK_BUFFER_USAGE_STORAGE_BUFFER_BIT); memcpy(rb.map, rays, sizeof rays);
    Buf ob[2]; VkDescriptorSet ds[2];
    for (int k = 0; k < 2; k++) {
        ob[k] = mk(NRAYS * 32, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
        VkDescriptorSetAllocateInfo dai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, dp, 1, &dsl};
        CHECK(vkAllocateDescriptorSets(dev, &dai, &ds[k]));
        VkWriteDescriptorSetAccelerationStructureKHR wa = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET_ACCELERATION_STRUCTURE_KHR, NULL, 1, &t.as};
        VkDescriptorBufferInfo bo = {ob[k].buf, 0, VK_WHOLE_SIZE}, br = {rb.buf, 0, VK_WHOLE_SIZE};
        VkWriteDescriptorSet w[3] = {
            {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, &wa, ds[k], 0, 0, 1, VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR},
            {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, ds[k], 1, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, NULL, &bo},
            {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, ds[k], 2, 0, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, NULL, &br}};
        vkUpdateDescriptorSets(dev, 3, w, 0, NULL);
    }

    VkCommandBuffer cb = begin();
    for (int k = 0; k < 2; k++) {
        // The previous pass's build read the instances and its trace read the structure: both before these writes.
        VkMemoryBarrier before = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR | VK_ACCESS_SHADER_READ_BIT,
                                  VK_ACCESS_TRANSFER_WRITE_BIT | VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR};
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR,
                             VK_PIPELINE_STAGE_TRANSFER_BIT | VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR, 0, 1, &before, 0, NULL, 0, NULL);
        vkCmdUpdateBuffer(cb, instb.buf, 0, sizeof frames[k], frames[k]);
        VkMemoryBarrier written = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_TRANSFER_WRITE_BIT,
                                   VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR};
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR, 0, 1, &written, 0, NULL, 0, NULL);
        pBuild(cb, 1, &ti, &pr);
        VkMemoryBarrier built = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR,
                                 VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR | VK_ACCESS_SHADER_READ_BIT};
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &built, 0, NULL, 0, NULL);
        vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
        vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1, &ds[k], 0, NULL);
        vkCmdPushConstants(cb, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, 8, &t.addr);
        vkCmdDispatch(cb, NRAYS, 1, 1);
    }
    submit(cb);

    char name[128];
    int bad = 0;
    for (int k = 0; k < 2; k++) {
        snprintf(name, sizeof name, "%s, pass %d", label, k);
        bad += check(ob[k].map, rays, want[k], NRAYS, baseFlags, name);
    }
    return bad;
}

int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "usage: rt_test <dir>\n"); return 2; }
    dir = argv[1];
    VkApplicationInfo app = {VK_STRUCTURE_TYPE_APPLICATION_INFO, NULL, "rt_test", 1, "none", 1, VK_API_VERSION_1_3};
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, NULL, 0, &app, 0, NULL, 0, NULL};
    VkInstance vki; CHECK(vkCreateInstance(&ici, NULL, &vki));
    uint32_t n = 1; VkResult er = vkEnumeratePhysicalDevices(vki, &n, &phys); if (er != VK_SUCCESS && er != VK_INCOMPLETE) { fprintf(stderr, "enumerate: %d\n", er); return 2; }
    VkPhysicalDeviceProperties pp; vkGetPhysicalDeviceProperties(phys, &pp);
    uint32_t en = 0; vkEnumerateDeviceExtensionProperties(phys, NULL, &en, NULL);
    VkExtensionProperties* ex = malloc(en * sizeof *ex); vkEnumerateDeviceExtensionProperties(phys, NULL, &en, ex);
    int hasAS = 0, hasRQ = 0;
    for (uint32_t i = 0; i < en; i++) { hasAS |= !strcmp(ex[i].extensionName, "VK_KHR_acceleration_structure"); hasRQ |= !strcmp(ex[i].extensionName, "VK_KHR_ray_query"); }
    printf("device %s: acceleration_structure %d ray_query %d\n", pp.deviceName, hasAS, hasRQ);
    if (!hasAS || !hasRQ) { printf("SKIP: extensions missing\n"); return 77; }
    VkPhysicalDeviceBufferDeviceAddressFeatures bda = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES, NULL, VK_TRUE};
    VkPhysicalDeviceRayQueryFeaturesKHR rq = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR, &bda, VK_TRUE};
    VkPhysicalDeviceAccelerationStructureFeaturesKHR af = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR, &rq, VK_TRUE};
    VkPhysicalDeviceFeatures2 f2 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, &af};
    f2.features.shaderInt64 = VK_TRUE;
    float prio = 1;
    VkDeviceQueueCreateInfo qi = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, NULL, 0, 0, 1, &prio};
    const char* dext[] = {"VK_KHR_acceleration_structure", "VK_KHR_ray_query", "VK_KHR_deferred_host_operations", "VK_KHR_buffer_device_address"};
    VkDeviceCreateInfo dci = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, &f2, 0, 1, &qi, 0, NULL, 4, dext};
    CHECK(vkCreateDevice(phys, &dci, NULL, &dev));
    pCreateAS = (void*)vkGetDeviceProcAddr(dev, "vkCreateAccelerationStructureKHR");
    pSizes = (void*)vkGetDeviceProcAddr(dev, "vkGetAccelerationStructureBuildSizesKHR");
    pAddr = (void*)vkGetDeviceProcAddr(dev, "vkGetAccelerationStructureDeviceAddressKHR");
    pBuild = (void*)vkGetDeviceProcAddr(dev, "vkCmdBuildAccelerationStructuresKHR");
    pBda = (void*)vkGetDeviceProcAddr(dev, "vkGetBufferDeviceAddress");
    vkGetDeviceQueue(dev, 0, 0, &queue);
    VkCommandPoolCreateInfo cpi = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, NULL, VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, 0};
    CHECK(vkCreateCommandPool(dev, &cpi, NULL, &pool));
    VkDescriptorSetLayoutBinding bind[3] = {
        {0, VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL},
        {1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL},
        {2, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL}};
    VkDescriptorSetLayoutCreateInfo lci = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 3, bind};
    CHECK(vkCreateDescriptorSetLayout(dev, &lci, NULL, &dsl));
    VkPushConstantRange pcr = {VK_SHADER_STAGE_COMPUTE_BIT, 0, 8};
    VkPipelineLayoutCreateInfo plci = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &dsl, 1, &pcr};
    CHECK(vkCreatePipelineLayout(dev, &plci, NULL, &layout));

    // The scene.
    const float quad[] = {0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 0};
    const uint32_t quadIdx[] = {0, 1, 2, 1, 3, 2};
    const float far[] = {0, 0, 5, 1, 0, 5, 0, 1, 5};
    const float tri3[] = {0, 0, 3, 1, 0, 3, 0, 1, 3};
    const float nan3[] = {0, 0, 0, NAN, 0, 0, 0, 1, 0};
    Geo ga[2] = {geo(quad, 4, quadIdx, 2), geo(far, 3, NULL, 1)};
    Geo gb = geo(tri3, 3, NULL, 1), gn = geo(nan3, 3, NULL, 1);
    Blas A = blas(ga, 2, NULL, 0), B = blas(&gb, 1, NULL, 0), N = blas(&gn, 1, NULL, 0);
    Inst in[8] = {
        inst(0, 5, 0xff, 0, A.as.addr),
        inst(10, 9, 0xff, 0, A.as.addr),
        inst(20, 2, 0xff, 0, N.as.addr),
        inst(30, 3, 0xff, 0, 0),
        inst(40, 4, 0xff, 0, A.as.addr),
        inst(50, 6, 0x01, 0, A.as.addr),
        inst(60, 7, 0xff, 0, B.as.addr),
        inst(70, 8, 0xff, VK_GEOMETRY_INSTANCE_TRIANGLE_FLIP_FACING_BIT_KHR, A.as.addr),
    };
    // Instance 4: (x, y) -> (-y, x) + (40, 0), row-major. Read column-major it would map (x, y) -> (y, -x).
    memset(in[4].m, 0, sizeof in[4].m);
    in[4].m[0][1] = -1; in[4].m[0][3] = 40; in[4].m[1][0] = 1; in[4].m[2][2] = 1;
    AS T = tlas(in, 8);

    const uint32_t CullBack = 0x10, CullFront = 0x20, SkipTriangles = 0x100;
    enum { NR = 17 };
    Ray rays[NR] = {
        ray(0.25f, 0.25f, 0, 0xff), ray(10.25f, 0.25f, 0, 0xff), ray(5, 5, 0, 0xff), ray(0.1f, 0.1f, 0, 0xff),
        ray(0.75f, 0.75f, 0, 0xff),                 // the quad's second triangle
        ray(20.25f, 0.25f, 0, 0xff),                // NaN triangle: inactive
        ray(30.25f, 0.25f, 0, 0xff),                // null BLAS reference
        ray(39.6f, 0.2f, 0, 0xff),                  // rotated instance: object (0.2, 0.4)
        ray(40.25f, -0.25f, 0, 0xff),               // where a column-major reading would put it
        ray(50.25f, 0.25f, 0, 0x02),                // mask mismatch
        ray(50.25f, 0.25f, 0, 0x01),                // mask match
        ray(60.25f, 0.25f, 0, 0xff),                // second BLAS
        ray(0.25f, 0.25f, CullBack, 0xff),          // back-facing: culled
        ray(0.25f, 0.25f, CullFront, 0xff),         // back-facing: kept
        ray(70.25f, 0.25f, CullBack, 0xff),         // flipped: front-facing, kept
        ray(70.25f, 0.25f, CullFront, 0xff),        // flipped: front-facing, culled
        ray(0.25f, 0.25f, SkipTriangles, 0xff),
    };
    Want want[NR] = {
        {1, 1, 0, 5, 0, 0, 0, 0.25f, 0.25f}, {1, 1, 1, 9, 0, 0, 0, 0.25f, 0.25f}, {0}, {1, 1, 0, 5, 0, 0, 0, 0.1f, 0.1f},
        {1, 1, 0, 5, 1, 0, 0, 0.75f, 0.75f},
        {0}, {0},
        {1, 1, 4, 4, 0, 0, 0, 0.2f, 0.4f},
        {0},
        {0}, {1, 1, 5, 6, 0, 0, 0, 0.25f, 0.25f},
        {1, 4, 6, 7, 0, 0, 0, 0.25f, 0.25f},
        {0}, {1, 1, 0, 5, 0, 0, 0, 0.25f, 0.25f},
        {1, 1, 7, 8, 0, 0, 1, 0.25f, 0.25f}, {0},
        {0},
    };
    int bad = 0;
    bad += trace("rt.spv", 0, 0x1, &T, rays, want, NR, "opaque");
    bad += trace("rt.noopaque.spv", 0, 0x2, &T, rays, want, NR, "noopaque");
    bad += trace("rt.addr.spv", 1, 0x1, &T, rays, want, NR, "opaque, address");
    bad += trace("rt.noopaque.addr.spv", 1, 0x2, &T, rays, want, NR, "noopaque, address");

    // MODE_UPDATE: the same structure rebuilt after its triangle moved from z = 0 to z = 2.
    float moving[] = {0, 0, 0, 1, 0, 0, 0, 1, 0};
    Geo gu = geo(moving, 3, NULL, 1);
    Blas U = blas(&gu, 1, NULL, VK_BUILD_ACCELERATION_STRUCTURE_ALLOW_UPDATE_BIT_KHR);
    Inst iu = inst(0, 1, 0xff, 0, U.as.addr);
    Ray ru = ray(0.25f, 0.25f, 0, 0xff);
    Want w1 = {1, 1, 0, 1, 0, 0, 0, 0.25f, 0.25f}, w3 = {1, 3, 0, 1, 0, 0, 0, 0.25f, 0.25f};
    AS TU = tlas(&iu, 1);
    bad += trace("rt.spv", 0, 0x1, &TU, &ru, &w1, 1, "update, before");
    for (int v = 0; v < 3; v++) ((float*)gu.vb.map)[v * 3 + 2] = 2;
    blasBuild(&U, VK_BUILD_ACCELERATION_STRUCTURE_MODE_UPDATE_KHR);
    TU = tlas(&iu, 1);
    bad += trace("rt.spv", 0, 0x1, &TU, &ru, &w3, 1, "update, after");

    // One command buffer, the same TLAS built twice from GPU-written instances (Kyty's pattern).
    bad += oneCommandBuffer(A.as.addr, "rt.noopaque.addr.spv", 0x2, "one command buffer, noopaque, address");
    bad += oneCommandBuffer(A.as.addr, "rt.spv", 0x1, "one command buffer, opaque");

    printf(bad ? "FAILED (%d mismatches)\n" : "PASSED\n", bad);
    return bad ? 1 : 0;
}
